"""The season model's stages, from the league as read to the season the engine
plays out: the players, each team's lineup, each team's score, and the games.

An override replaces one stage's values and leaves the rest of that stage as
worked out, and every later stage is worked out from what it was given. Each
team starts its highest-projected lineup in every week still to come. A matchup
counts once ESPN settles it, and until then is played out from pregame
projections, whatever has been scored in it so far.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from espn_fantasy import (
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflSeasonSchedule,
    Player,
    PlayerRead,
    Roster,
    Team,
    read_players,
)
from espn_fantasy.transport import EspnHttpClient
from fantasy_engine import (
    Fixture,
    LineupCandidate,
    PlayerGame,
    Position,
    Result,
    Season,
    Starter,
    TeamScore,
    Winner,
    bye_count,
    lineup_score,
    matchup_chance,
    optimize_current_lineup,
)

from .availability import Participation, espn_availability, espn_participation
from .engine_terms import POSITIONS, player_game

SEASON_RUNS = 2_000
"""Sized so the calculation adds about half a second to a turn on a small
two-core host while it runs inside the turn."""

SEASON_SEED = 0
"""Fixed, so a turn and the next give the same odds when nothing changed."""

PROJECTION_AGE = 900.0
"""Seconds a later week's projections are used for before they are asked for
again, since ESPN moves those in batches rather than minute by minute."""

_WINNERS = {"HOME": Winner.HOME, "AWAY": Winner.AWAY, "TIE": Winner.TIE}

type Sits = Literal["no game", "ruled out", "set"]


def unsupported(league: League) -> str | None:
    """Why the season cannot be played out for this league at all, before
    anything is read for it."""
    if not league.ranks_on_record:
        return f"the {league.scoring_type} format ranks on no record"
    return None


def season_weeks(schedule: LeagueSchedule, *, current_week: int) -> tuple[int, ...]:
    """The weeks still to be played whose projections are read: every week of
    the current matchup period and the ones after it, except the current week,
    whose projections come with the rosters."""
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


async def read_week_projections(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    week: int,
    max_age: float = PROJECTION_AGE,
) -> PlayerRead:
    """Every rostered player's projection for one week. Asked for by pool
    status rather than by id, so a roster move elsewhere in the league leaves
    the read where it was."""
    return await read_players(
        http,
        season=season,
        league_id=league_id,
        scoring_period=week,
        pool_statuses=("ONTEAM",),
        limit=None,
        max_age=max_age,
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


@dataclass(frozen=True)
class Overrides:
    projections: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """Points if he plays, by player id and week, in place of ESPN's figure."""

    plays: Mapping[tuple[int, int], bool] = field(default_factory=dict)
    """Whether a player plays, by player id and week, in place of his
    designation. Playing gives no game to a player whose club has none."""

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
    """His club's game that week, which a lock is read from; nothing on a bye."""

    club: int | None
    facing: int | None
    projection: float
    """Points if he plays: ESPN's figure, a missing one counting as zero."""

    projection_set: bool
    sits: Sits | None
    """Why he scores nothing whatever he is projected for."""

    def starter(self) -> Starter:
        if self.position is None:
            raise ValueError(f"{self.player.name} plays no position the odds can score")
        return Starter(
            self.position,
            0.0 if self.sits else self.projection,
            club=self.club,
            facing=self.facing,
        )


@dataclass(frozen=True, slots=True)
class TeamWeek:
    team_id: int
    week: int
    starters: tuple[PlayerWeek, ...]


@dataclass(frozen=True, slots=True)
class Game:
    """A regular-season matchup still to be played."""

    matchup_period: int
    home: int
    away: int
    home_win_chance: float
    set: bool


@dataclass(frozen=True)
class SeasonStages:
    players: tuple[PlayerWeek, ...]
    lineups: tuple[TeamWeek, ...]
    scores: Mapping[tuple[int, int], TeamScore]
    """By matchup period and team id."""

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
    """Each player's projection for the week the read was asked for. A player
    missing here, or carrying no figure, scores nothing."""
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


def _players(reads: SeasonReads, overrides: Overrides) -> tuple[PlayerWeek, ...]:
    league, nfl = reads.league, reads.nfl
    current = league.current_scoring_period
    projections = {
        week: _week_projections(read, season=league.season)
        for week, read in reads.figures.items()
    }
    projections[current] = _roster_projections(reads.rosters)
    players = []
    for week in played_out_weeks(reads.schedule):
        figures = projections.get(week, {})
        for roster in reads.rosters:
            for entry in roster.entries:
                player = entry.player
                key = (player.player_id, week)
                # A designation and ESPN's lock flag speak to this week, and a
                # later week ESPN expects him to miss already carries no
                # projection.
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
                players.append(
                    PlayerWeek(
                        player=player,
                        team_id=roster.team_id,
                        week=week,
                        position=POSITIONS.get(player.default_position_id),
                        slot=entry.lineup_slot_id,
                        game=game,
                        club=None if fixture is None else player.pro_team_id,
                        facing=None
                        if fixture is None
                        else fixture.opponent_of(player.pro_team_id),
                        projection=figures.get(player.player_id, 0.0)
                        if projection is None
                        else projection,
                        projection_set=projection is not None,
                        sits=sits,
                    )
                )
    held = {(player.player.player_id, player.week) for player in players}
    for key in (*overrides.projections, *overrides.plays):
        if key not in held:
            player_id, week = key
            raise ValueError(
                f"player {player_id} is on no roster in week {week}, or week"
                f" {week} is not one the model plays out"
            )
    return tuple(players)


def _lineups(reads: SeasonReads, players: Sequence[PlayerWeek]) -> tuple[TeamWeek, ...]:
    """Each team's highest-projected lineup in each week, before kickoff."""
    held: dict[tuple[int, int], list[PlayerWeek]] = {}
    for player in players:
        held.setdefault((player.team_id, player.week), []).append(player)
    lineups = []
    for week in played_out_weeks(reads.schedule):
        for team in reads.teams:
            roster = held.get((team.team_id, week), [])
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
            lineups.append(TeamWeek(team.team_id, week, starters))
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


def _score(
    scores: Mapping[tuple[int, int], TeamScore], period: int, team: int
) -> TeamScore:
    score = scores.get((period, team))
    if score is None:
        raise ValueError(f"no score for team {team} in period {period}")
    return score


def _refuse_unplayable_chances(
    chances: Mapping[tuple[int, int], float],
    season: Season,
) -> None:
    """A set chance has to name a matchup its team can still play, since one
    that cannot apply would change nothing and say nothing.

    Whether a team reaches a playoff round is only known in each run until the
    seeds are fixed, so a chance for a round it reaches in some runs stands.
    """
    playing = {
        (fixture.period, team)
        for fixture in season.to_play
        for team in (fixture.home, fixture.away)
    }
    decided = set()
    knocked_out: dict[int, int] = {}
    for result in season.playoff_results:
        decided |= {(result.period, result.home), (result.period, result.away)}
        if result.winner is not Winner.TIE:
            loser = result.away if result.winner is Winner.HOME else result.home
            knocked_out[loser] = result.period
    seeds = season.seeds
    field = None if seeds is None else set(seeds[: season.playoff_teams])
    byes = set() if seeds is None else set(seeds[: bye_count(season.playoff_teams)])
    first_round = season.playoff_periods[0] if season.playoff_periods else None
    for period, team in chances:
        if team not in season.divisions:
            raise ValueError(f"team {team} is not in this league")
        if (period, team) in playing:
            continue
        if (
            period in season.playoff_periods
            and (period, team) not in decided
            and (field is None or team in field)
            and not (period == first_round and team in byes)
            and knocked_out.get(team, period) >= period
        ):
            continue
        raise ValueError(
            f"team {team} has no matchup still to be played in matchup period {period}"
        )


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
    players = _players(reads, given)
    lineups = _lineups(reads, players)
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
    _refuse_unplayable_chances(given.chances, season)

    games = []
    for fixture in to_play:
        home_score, away_score = (
            _score(scores, fixture.period, team)
            for team in (fixture.home, fixture.away)
        )
        home_set = given.chances.get((fixture.period, fixture.home))
        away_set = given.chances.get((fixture.period, fixture.away))
        if (
            home_set is not None
            and away_set is not None
            and abs(home_set + away_set - 1.0) > 1e-9
        ):
            raise ValueError(
                f"teams {fixture.home} and {fixture.away} meet in period"
                f" {fixture.period} with set chances of {home_set} and"
                f" {away_set}, which do not add up to 1"
            )
        if home_set is not None:
            chance = home_set
        elif away_set is not None:
            chance = 1.0 - away_set
        else:
            chance = matchup_chance(home_score, away_score)
        games.append(
            Game(
                matchup_period=fixture.period,
                home=fixture.home,
                away=fixture.away,
                home_win_chance=chance,
                set=home_set is not None or away_set is not None,
            )
        )
    return SeasonStages(players, lineups, scores, tuple(games), season)
