"""The season model's stages, from the league as read to the season the engine
plays out: the players, each team's lineup, each team's score, and the games.

An override replaces one stage's values and leaves the rest of that stage as
worked out, and every later stage is worked out from what it was given. Each
team starts its highest-projected lineup in every week still to come. A matchup
counts once ESPN settles it or its period has passed, and until then is played
out from pregame projections, whatever has been scored in it so far.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from espn_fantasy import (
    BENCH_SLOT,
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflSeasonSchedule,
    Player,
    PlayerRead,
    Roster,
    Team,
)
from fantasy_engine import (
    Fixture,
    LineupCandidate,
    LockState,
    PlayerGame,
    Position,
    Result,
    Season,
    Starter,
    TeamScore,
    Winner,
    lineup_score,
    matchup_chance,
    optimize_current_lineup,
    player_locks,
    set_chance,
)

from .availability import Participation, espn_availability, espn_participation
from .engine_terms import POSITIONS, player_game
from .pulled import pulled

SEASON_RUNS = 2_000
"""Sized so the calculation adds about half a second to a turn on a small
two-core host while it runs inside the turn."""

SEASON_SEED = 0
"""Fixed, so a turn and the next give the same odds when nothing changed."""

_WINNERS = {"HOME": Winner.HOME, "AWAY": Winner.AWAY, "TIE": Winner.TIE}

type Sits = Literal["no game", "ruled out", "set"]


def unsupported(league: League) -> str | None:
    """Why the season cannot be played out for this league at all, before
    anything is read for it."""
    if not league.ranks_on_record:
        return f"the {league.scoring_type} format ranks on no record"
    return None


def season_weeks(schedule: LeagueSchedule, *, current_week: int) -> tuple[int, ...]:
    """The weeks whose projections are read: all of `played_out_weeks` except
    the current week, whose projections come with the rosters."""
    return tuple(week for week in played_out_weeks(schedule) if week != current_week)


def played_out_weeks(schedule: LeagueSchedule) -> tuple[int, ...]:
    """Every week of the current matchup period and the ones after it."""
    return tuple(
        sorted(
            week
            for period, weeks in schedule.scoring_periods.items()
            if period >= schedule.current_matchup_period
            for week in weeks
        )
    )


@dataclass(frozen=True)
class SeasonReads:
    league: League
    schedule: LeagueSchedule
    teams: Sequence[Team]
    rosters: Sequence[Roster]
    figures: Mapping[int, PlayerRead]
    """One read per week in `season_weeks`. The rosters carry each player's
    projection for the current week."""

    nfl: NflSeasonSchedule
    now: datetime
    if_plays: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """By player id and week, for a week ESPN pulled, the points it projected
    before: what a player set to play scores."""

    unrostered: Mapping[int, PlayerRead] = field(default_factory=dict)
    """A read of the players `pickups` names, for each week it names them in."""


@dataclass(frozen=True)
class Overrides:
    rosters: Mapping[tuple[int, int], int | None] = field(default_factory=dict)
    """The team a player is on, by player id and week, in place of the rosters
    as read, and nothing for a player on none."""

    projections: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """Points if he plays, by player id and week, in place of ESPN's figure."""

    plays: Mapping[tuple[int, int], bool] = field(default_factory=dict)
    """Whether a player plays, by player id and week, in place of his
    designation. Playing gives no game to a player whose club has none."""

    lineups: Mapping[tuple[int, int], frozenset[int]] = field(default_factory=dict)
    """A team's starters, by team id and week, in place of its best lineup."""

    chances: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """A team's chance of winning its matchup, by matchup period and team id."""


@dataclass(frozen=True, slots=True)
class PlayerWeek:
    """A rostered player in one week the model plays out."""

    player: Player
    team_id: int
    week: int
    position: Position | None
    """Nothing for a position the engine does not score, which refuses the
    season only if he would start."""

    slot: int
    game: PlayerGame | None
    """His club's game that week, which a lock is read from; nothing on a bye
    or with no club."""

    facing: int | None
    """The club his game that week is against, and nothing without one."""

    projection: float
    """Points if he plays: ESPN's figure unless one was set, a missing one
    counting as zero, or for a player set to play in a week ESPN pulled, what
    it projected before."""

    projection_set: bool
    sits: Sits | None
    """Why he scores nothing whatever he is projected for."""

    def starter(self) -> Starter:
        if self.position is None:
            raise ValueError(f"{self.player.name} plays no position the odds can score")
        return Starter(
            self.position,
            0.0 if self.sits else self.projection,
            club=None if self.facing is None else self.player.pro_team_id,
            facing=self.facing,
        )


@dataclass(frozen=True, slots=True)
class TeamWeek:
    team_id: int
    week: int
    starters: tuple[PlayerWeek, ...]
    set: bool


@dataclass(frozen=True, slots=True)
class Game:
    """A regular-season matchup still to be played."""

    matchup_period: int
    home: int
    away: int
    home_score: TeamScore
    away_score: TeamScore
    home_win_chance: float
    set: bool


@dataclass(frozen=True)
class SeasonStages:
    players: tuple[PlayerWeek, ...]
    lineups: tuple[TeamWeek, ...]
    games: tuple[Game, ...]
    season: Season


def _result(matchup: Matchup, away: MatchupSide) -> Result:
    """ESPN's winner once it has decided the matchup, and until then whoever
    has more points."""
    home = matchup.home
    if matchup.decision is not None:
        winner = _WINNERS[matchup.decision]
    elif home.points == away.points:
        winner = Winner.TIE
    else:
        winner = Winner.HOME if home.points > away.points else Winner.AWAY
    return Result(
        period=matchup.matchup_period,
        home=home.team_id,
        away=away.team_id,
        home_points=home.points,
        away_points=away.points,
        winner=winner,
    )


def _week_projections(read: PlayerRead, *, season: int) -> dict[int, float]:
    """Each player's projection for the week the read was asked for."""
    projections: dict[int, float] = {}
    for player in read.players:
        line = player.pregame_projection(
            season=season, scoring_period=read.scoring_period
        )
        if line is not None and line.points is not None:
            projections[player.player_id] = line.points
    return projections


def _roster_projections(rosters: Iterable[Roster]) -> dict[int, float]:
    return {
        entry.player.player_id: entry.projection.points
        for roster in rosters
        for entry in roster.entries
        if entry.projection is not None and entry.projection.points is not None
    }


def pickups(
    rosters: Iterable[Roster], moves: Mapping[tuple[int, int], int | None]
) -> dict[tuple[int, int], int]:
    """The players `moves` puts on a team from no roster, by player id and
    week, with the team."""
    rostered = {
        entry.player.player_id for roster in rosters for entry in roster.entries
    }
    return {
        key: team_id
        for key, team_id in moves.items()
        if team_id is not None and key[0] not in rostered
    }


def _check(reads: SeasonReads, overrides: Overrides) -> None:
    """Refuses a value set for a week the model does not play out, a team the
    league does not have, or a player on no roster as read or as set. One set
    for a week he spends on no roster bears on nothing, and stands."""
    weeks = played_out_weeks(reads.schedule)
    known = {
        entry.player.player_id for roster in reads.rosters for entry in roster.entries
    }
    known.update(
        player_id for player_id, _ in pickups(reads.rosters, overrides.rosters)
    )
    for player_id, week in (
        *overrides.rosters,
        *overrides.projections,
        *overrides.plays,
    ):
        if week not in weeks:
            raise ValueError(f"week {week} is not one the model plays out")
        if player_id not in known:
            raise ValueError(f"player {player_id} is on no roster, as read or as set")
    for _, week in overrides.lineups:
        if week not in weeks:
            raise ValueError(f"week {week} is not one the model plays out")
    in_league = {team.team_id for team in reads.teams}
    for team_id in (
        *overrides.rosters.values(),
        *(team_id for team_id, _ in overrides.lineups),
    ):
        if team_id is not None and team_id not in in_league:
            raise ValueError(f"team {team_id} is not in this league")


def _locked(player_id: int, game: PlayerGame | None, now: datetime) -> bool:
    lock = player_locks({player_id: game}, now=now)[player_id]
    return lock.state is LockState.LOCKED


def _move_waits(reads: SeasonReads, player: Player, week: int) -> bool:
    """Whether his game that week has locked, which holds a move of his until
    a later one."""
    game = player_game(
        reads.nfl,
        player,
        scoring_period=week,
        locked=week == reads.league.current_scoring_period and player.roster_locked,
    )
    return _locked(player.player_id, game, reads.now)


def _rosters(
    reads: SeasonReads, overrides: Overrides
) -> dict[int, list[tuple[Player, int, int]]]:
    """Each week's players, with the team each is on and the lineup slot he
    holds there. A player who changes team starts on its bench."""
    as_read = {
        entry.player.player_id: (roster.team_id, entry)
        for roster in reads.rosters
        for entry in roster.entries
    }
    held: dict[int, list[tuple[Player, int, int]]] = {}
    for week in played_out_weeks(reads.schedule):
        held[week] = []
        for player_id, (team_id, entry) in as_read.items():
            on = overrides.rosters.get((player_id, week), team_id)
            if on == team_id or _move_waits(reads, entry.player, week):
                held[week].append((entry.player, team_id, entry.lineup_slot_id))
            elif on is not None:
                held[week].append((entry.player, on, BENCH_SLOT))
    unrostered = {
        (player.player_id, week): player
        for week, read in reads.unrostered.items()
        for player in read.players
    }
    for (player_id, week), on in pickups(reads.rosters, overrides.rosters).items():
        joining = unrostered.get((player_id, week))
        if joining is None:
            raise ValueError(f"ESPN returned no player {player_id} for week {week}")
        if not _move_waits(reads, joining, week):
            held[week].append((joining, on, BENCH_SLOT))
    return held


def _players(reads: SeasonReads, overrides: Overrides) -> tuple[PlayerWeek, ...]:
    league, nfl = reads.league, reads.nfl
    current = league.current_scoring_period
    projections: dict[int, dict[int, float]] = {}
    for week, read in (*reads.figures.items(), *reads.unrostered.items()):
        projections.setdefault(week, {}).update(
            _week_projections(read, season=league.season)
        )
    projections.setdefault(current, {}).update(_roster_projections(reads.rosters))
    players = []
    for week, members in _rosters(reads, overrides).items():
        figures = projections.get(week, {})
        for player, team_id, slot in members:
            key = (player.player_id, week)
            # A designation and ESPN's lock flag speak to this week, and a later
            # week ESPN expects him to miss already carries no projection.
            game = player_game(
                nfl,
                player,
                scoring_period=week,
                locked=week == current and player.lineup_locked,
            )
            ruled_out = (
                week == current
                and espn_participation(
                    espn_availability(player, observed_at=reads.now).status
                )
                is Participation.EXCLUDED
            )
            plays = overrides.plays.get(key)
            sits: Sits | None = None
            if game is None:
                sits = "no game"
            elif plays is False:
                sits = "set"
            elif ruled_out and plays is None:
                sits = "ruled out"
            fixture = nfl.team_week(player.pro_team_id, week).game
            projection = overrides.projections.get(key)
            figure = figures.get(player.player_id, 0.0)
            before = reads.if_plays.get(key)
            if plays and before is not None and pulled(figure, before):
                figure = before
            players.append(
                PlayerWeek(
                    player=player,
                    team_id=team_id,
                    week=week,
                    position=POSITIONS.get(player.default_position_id),
                    slot=slot,
                    game=game,
                    facing=None
                    if fixture is None
                    else fixture.opponent_of(player.pro_team_id),
                    projection=figure if projection is None else projection,
                    projection_set=projection is not None,
                    sits=sits,
                )
            )
    return tuple(players)


def _lineups(
    reads: SeasonReads, players: Sequence[PlayerWeek], overrides: Overrides
) -> tuple[TeamWeek, ...]:
    """Each team's highest-projected lineup in each week, before kickoff, or the
    starters set in its place. A player whose game has locked keeps the seat he
    has either way, and a starter set who is not on the team that week does not
    start."""
    held: dict[tuple[int, int], list[PlayerWeek]] = {}
    for player in players:
        held.setdefault((player.team_id, player.week), []).append(player)
    starting = reads.league.roster.starting_slot_counts
    named: dict[int, set[int]] = {}
    on_team: dict[int, set[int]] = {}
    lineups = []
    for week in played_out_weeks(reads.schedule):
        for team in reads.teams:
            roster = held.get((team.team_id, week), [])
            fixed = overrides.lineups.get((team.team_id, week))
            if fixed is not None:
                named.setdefault(team.team_id, set()).update(fixed)
                on_team.setdefault(team.team_id, set()).update(
                    player.player.player_id for player in roster
                )
                starters = tuple(
                    player
                    for player in roster
                    if (
                        player.slot in starting
                        if _locked(player.player.player_id, player.game, reads.now)
                        else player.player.player_id in fixed
                    )
                )
                lineups.append(TeamWeek(team.team_id, week, starters, set=True))
                continue
            # The optimizer refuses a roster with nobody on it.
            if not roster:
                lineups.append(TeamWeek(team.team_id, week, (), set=False))
                continue
            best = optimize_current_lineup(
                [
                    LineupCandidate(
                        player_id=player.player.player_id,
                        eligible_slots=frozenset(player.player.eligible_slots),
                        slot=player.slot,
                        game=player.game,
                        projection=player.projection,
                        ruled_out=player.sits in ("ruled out", "set"),
                    )
                    for player in roster
                ],
                starting_slots=reads.league.roster.starting_slot_counts,
                now=reads.now,
            )
            by_id = {player.player.player_id: player for player in roster}
            starters = tuple(
                by_id[placement.player_id] for placement in best.placements
            )
            lineups.append(TeamWeek(team.team_id, week, starters, set=False))
    for team_id, players_named in named.items():
        if missing := sorted(players_named - on_team[team_id]):
            raise ValueError(
                f"player {missing[0]} is not on team {team_id} in any week its"
                " lineup is set for"
            )
    return tuple(lineups)


def _scores(
    reads: SeasonReads, lineups: Sequence[TeamWeek]
) -> dict[tuple[int, int], TeamScore]:
    by_week = {(lineup.team_id, lineup.week): lineup for lineup in lineups}
    schedule = reads.schedule
    return {
        (period, team.team_id): lineup_score(
            [player.starter() for player in by_week[(team.team_id, week)].starters]
            for week in schedule.scoring_periods[period]
        )
        for period in schedule.matchup_periods()
        if period >= schedule.current_matchup_period
        for team in reads.teams
    }


def season_stages(
    reads: SeasonReads, overrides: Overrides | None = None
) -> SeasonStages:
    """Every stage of the season as the engine plays it out. A league the model
    cannot play out, or an override that matches nothing in it, is refused
    rather than answered."""
    given = overrides or Overrides()
    schedule = reads.schedule
    held = {roster.team_id for roster in reads.rosters}
    unread = [team.team_id for team in reads.teams if team.team_id not in held]
    if unread:
        raise ValueError(f"no roster was read for team {unread[0]}")
    _check(reads, given)
    players = _players(reads, given)
    lineups = _lineups(reads, players, given)
    scores = _scores(reads, lineups)

    current = schedule.current_matchup_period
    regular = schedule.regular_season_matchup_periods
    played: list[Result] = []
    playoff_results: list[Result] = []
    to_play: list[Fixture] = []
    for matchup in schedule.matchups:
        away = matchup.away
        if away is None:
            continue
        decided = matchup.settled or matchup.matchup_period < current
        if matchup.matchup_period > regular:
            if decided:
                playoff_results.append(_result(matchup, away))
        elif decided:
            played.append(_result(matchup, away))
        else:
            to_play.append(
                Fixture(matchup.matchup_period, matchup.home.team_id, away.team_id)
            )
    # ESPN updates the seeding in the nightly run that settles matchups, so
    # its seeds are final once every regular-season matchup is settled.
    seeds = None
    if all(
        matchup.settled
        for matchup in schedule.regular_season().matchups
        if matchup.away is not None
    ):
        seeds = [
            team.team_id
            for team in sorted(
                reads.teams, key=lambda team: (team.playoff_seed, team.team_id)
            )
        ]
    league = reads.league
    season = Season(
        divisions={team.team_id: team.division_id for team in reads.teams},
        played=played,
        to_play=to_play,
        playoff_periods=[
            period for period in schedule.matchup_periods() if period > regular
        ],
        scores=scores,
        playoff_teams=league.playoff_team_count,
        tiebreaker=league.standings.seeding_tiebreaker,
        reseed=league.standings.playoff_reseed,
        seeds=seeds,
        playoff_results=playoff_results,
        chances=dict(given.chances),
    )
    games = []
    for fixture in to_play:
        home_score = scores[(fixture.period, fixture.home)]
        away_score = scores[(fixture.period, fixture.away)]
        chance = set_chance(season, fixture.period, fixture.home, fixture.away)
        games.append(
            Game(
                matchup_period=fixture.period,
                home=fixture.home,
                away=fixture.away,
                home_score=home_score,
                away_score=away_score,
                home_win_chance=matchup_chance(home_score, away_score)
                if chance is None
                else chance,
                set=chance is not None,
            )
        )
    return SeasonStages(players, lineups, tuple(games), season)
