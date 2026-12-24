"""The season model's stages, from the league as read to the season the engine
plays out: the players, each team's lineup, each team's score, and the games.

An override replaces one stage's values and leaves the rest of that stage as
worked out, and every later stage is worked out from what it was given. Each
team plans on its best lineup in every week still to come where none is set, and
its bench covers for a starter who sits. A matchup counts once ESPN settles it
or its period has passed, and until then is played out from pregame projections,
whatever has been scored in it so far.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Literal

from espn_fantasy import (
    BENCH_SLOT,
    FREE_AGENCY,
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflSeasonSchedule,
    Player,
    Roster,
    Team,
    Transaction,
    trades_under_review,
)
from fantasy_engine import (
    Fixture,
    LineupCandidate,
    LineupPlayer,
    LockState,
    PlayerGame,
    Position,
    Result,
    Season,
    Starter,
    TeamScore,
    Winner,
    held_by_kickoff,
    lineup_score,
    matchup_chance,
    matchup_score,
    optimize_current_lineup,
    player_locks,
    seat_arrivals,
    set_chance,
)
from fantasy_engine.playing_chance import Health
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.uncertain_week import Candidate, uncertain_week

from .availability import Participation, espn_availability, espn_participation
from .engine_terms import (
    POSITIONS,
    league_points,
    miss_chances,
    player_game,
    scoring,
    turnover,
)
from .pulled import pulled

SEASON_RUNS = 2_000
"""Sized so the calculation takes about half a second on a small two-core
host."""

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
class Trade:
    """Players who change team together, when ESPN processes the trade."""

    moves: Mapping[int, int | None]
    """The team each player goes to, by player id, in the order the trade lists
    them, and nothing for one the trade drops."""

    accepted_at: datetime | None = None
    """When it was or is to be accepted, and nothing for now."""

    processed_at: datetime | None = None
    """When ESPN processes it, which ESPN publishes for a trade under review,
    and nothing where it is worked out from the acceptance."""

    transaction_id: str | None = None
    """ESPN's, for a trade already accepted."""


def under_review(pending: Iterable[Transaction]) -> tuple[Trade, ...]:
    """Every trade in the league accepted and waiting out its review, from what
    is outstanding, each processed when ESPN says it will be."""
    return tuple(
        Trade(
            moves={
                item.player_id: None
                if item.to_team_id == FREE_AGENCY
                else item.to_team_id
                for item in record.items
            },
            accepted_at=record.accepted_at,
            processed_at=record.processed_at,
            transaction_id=record.transaction_id,
        )
        for record in trades_under_review(pending)
    )


@dataclass(frozen=True)
class SeasonReads:
    league: League
    schedule: LeagueSchedule
    teams: Sequence[Team]
    rosters: Sequence[Roster]
    figures: Sequence[Player]
    """Every rostered player, and every player a set roster brings in, carrying
    his projected stat line for each week in `played_out_weeks`. The current
    week's is read from the rosters."""

    nfl: NflSeasonSchedule
    now: datetime
    if_plays: Mapping[tuple[int, int], Mapping[int, float]] = field(
        default_factory=dict
    )
    """By player id and week, for a week ESPN pulled, the stat line it
    projected before: what a player hurt or set to play scores."""

    health: Mapping[int, Health] = field(default_factory=dict)
    """How each player stands before his club's coming game, which his chance
    of missing it and the ones after it is read from. One left out plays every
    game he is not ruled out of."""

    unrostered: Sequence[Player] = ()
    """The players `pickups` names, as read for the current week, carrying its
    projection."""

    trades: Sequence[Trade] = ()
    """The trades under review, which are played out as ESPN processes them."""


@dataclass(frozen=True)
class Overrides:
    rosters: Mapping[tuple[int, int], int | None] = field(default_factory=dict)
    """The team a player is on, by player id and week, in place of the rosters
    as read, and nothing for a player on none."""

    scoring: Mapping[int, Rule] = field(default_factory=dict)
    """Rules by stat id, each in place of the league's whole rule for its stat."""

    projections: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """Points if he plays, by player id and week, in place of his scored
    projection."""

    plays: Mapping[tuple[int, int], bool] = field(default_factory=dict)
    """Whether a player plays, by player id and week, in place of his
    designation. Playing gives no game to a player whose club has none."""

    lineups: Mapping[tuple[int, int], frozenset[int] | None] = field(
        default_factory=dict
    )
    """A team's starters, by team id and week, in place of its best lineup, and
    nothing for the lineup it has set: its players in starting slots that week,
    those a trade brought seated where ESPN seats them."""

    trades: Sequence[Trade] = ()
    """Trades played out beside those under review, as accepted."""

    vetoed: frozenset[str] = frozenset()
    """Trades under review, by ESPN's transaction id, played out as vetoed."""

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
    """Points if he plays: ESPN's projected stat line scored by the run's rules
    unless a figure was set, a missing one counting as zero, or for a player
    hurt or set to play in a week ESPN pulled, the line it projected before."""

    projection_set: bool
    sits: Sits | None
    """Why he scores nothing whatever he is projected for."""

    sit_chance: float = 0.0
    """The chance he misses a game nothing here says he sits."""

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
    score: TeamScore
    """Over who of its players plays."""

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
    league does not have, a player on no roster as read or as set, a trade of
    one on no roster as read, a veto of a trade not under review, or a starter
    never on the team that names him. One set for a week he spends on no
    roster, or off that team, bears on nothing, and stands."""
    weeks = played_out_weeks(reads.schedule)
    rostered = {
        entry.player.player_id for roster in reads.rosters for entry in roster.entries
    }
    known = rostered | {
        player_id for player_id, _ in pickups(reads.rosters, overrides.rosters)
    }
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
    for trade in overrides.trades:
        if moving := sorted(set(trade.moves) - rostered):
            raise ValueError(
                f"player {moving[0]} is on no roster as read, and a trade moves"
                " only players who are"
            )
    in_review = {trade.transaction_id for trade in reads.trades}
    if unknown := sorted(overrides.vetoed - in_review):
        raise ValueError(f"no trade under review is {unknown[0]}")
    in_league = {team.team_id for team in reads.teams}
    for team_id in (
        *overrides.rosters.values(),
        *(team_id for team_id, _ in overrides.lineups),
        *(team_id for trade in overrides.trades for team_id in trade.moves.values()),
    ):
        if team_id is not None and team_id not in in_league:
            raise ValueError(f"team {team_id} is not in this league")
    ever_on = {
        (roster.team_id, entry.player.player_id)
        for roster in reads.rosters
        for entry in roster.entries
    }
    ever_on.update(
        (team_id, player_id)
        for (player_id, _), team_id in overrides.rosters.items()
        if team_id is not None
    )
    ever_on.update(
        (team_id, player_id)
        for trade in (*reads.trades, *overrides.trades)
        for player_id, team_id in trade.moves.items()
        if team_id is not None
    )
    for (team_id, _), named in overrides.lineups.items():
        if missing := sorted(
            player_id
            for player_id in named or ()
            if (team_id, player_id) not in ever_on
        ):
            raise ValueError(
                f"player {missing[0]} is never on team {team_id}, as read or as set"
            )


def _move_waits(reads: SeasonReads, player: Player, week: int) -> bool:
    """Whether his game that week has locked, which holds a move of his until
    a later one."""
    game = player_game(
        reads.nfl,
        player,
        scoring_period=week,
        locked=week == reads.league.current_scoring_period and player.roster_locked,
    )
    lock = player_locks({player.player_id: game}, now=reads.now)[player.player_id]
    return lock.state is LockState.LOCKED


def period_at(schedule: NflSeasonSchedule, at: datetime) -> tuple[int, datetime] | None:
    """The scoring period ESPN is on at `at`, and when it turns over."""
    for period in sorted({week for _, week in schedule.games}):
        ends = turnover(schedule, period)
        if ends is not None and ends > at:
            return period, ends
    return None


def _exchanged(trade: Trade, players: Mapping[int, Player]) -> list[Player]:
    """The players a trade sends to another team, whose games decide when it
    lands; a player it drops goes with it."""
    return [
        players[player_id]
        for player_id, team_id in trade.moves.items()
        if team_id is not None and player_id in players
    ]


def _deadline(
    reads: SeasonReads, trade: Trade, players: Mapping[int, Player]
) -> datetime:
    """When ESPN processes a trade: the end of its review, unless a player it
    exchanges has a game in the period it is accepted in that kicks off by
    then, played already or not, and then when that period turns over."""
    if trade.processed_at is not None:
        return trade.processed_at
    accepted = trade.accepted_at or reads.now
    review = timedelta(hours=reads.league.trade.review_window_hours)
    period = period_at(reads.nfl, accepted)
    if period is not None:
        week, turns = period
        games = {
            player.player_id: player_game(
                reads.nfl, player, scoring_period=week, locked=False
            )
            for player in _exchanged(trade, players)
        }
        if held_by_kickoff(games, review=review, now=accepted):
            return turns
    return accepted + review


def _lands(
    reads: SeasonReads, deadline: datetime, exchanged: Sequence[Player]
) -> int | None:
    """The first week a player the trade exchanges plays in, with none of
    their games that week locked when it is processed, from which it holds."""
    for week in played_out_weeks(reads.schedule):
        locks = player_locks(
            {
                player.player_id: player_game(
                    reads.nfl, player, scoring_period=week, locked=False
                )
                for player in exchanged
            },
            now=deadline,
        ).values()
        states = {lock.state for lock in locks}
        if states - {LockState.NO_GAME} and LockState.LOCKED not in states:
            return week
    return None


def _traded(
    reads: SeasonReads,
    overrides: Overrides,
    as_read: Mapping[int, tuple[Player, int, int]],
) -> dict[tuple[int, int], tuple[int | None, int]]:
    """The team and slot of each player a trade moves, by player id and week,
    from the week it lands. Each arrival takes a starting slot left open that
    he can fill, in the order the trade lists him, or the bench, and a later
    trade moving him again takes over from its own week."""
    played = [
        trade for trade in reads.trades if trade.transaction_id not in overrides.vetoed
    ]
    players = {player_id: player for player_id, (player, _, _) in as_read.items()}
    weeks = played_out_weeks(reads.schedule)

    def seated(player_id: int, slot: int) -> LineupPlayer:
        return LineupPlayer(
            player_id, frozenset(players[player_id].eligible_slots), slot, game=None
        )

    placed: dict[tuple[int, int], tuple[int | None, int]] = {}
    for deadline, trade in sorted(
        (
            (_deadline(reads, trade, players), trade)
            for trade in (*played, *overrides.trades)
        ),
        key=lambda timed: timed[0],
    ):
        landing = _lands(reads, deadline, _exchanged(trade, players))
        if landing is None:
            continue
        moving = {
            player_id: team_id
            for player_id, team_id in trade.moves.items()
            if player_id in players
        }
        where = {
            player_id: placed.get((player_id, landing), (team_id, slot))
            for player_id, (_, team_id, slot) in as_read.items()
        }
        seats: dict[int, int] = {}
        for receiving in {to for to in moving.values() if to is not None}:
            arrivals = seat_arrivals(
                [
                    seated(player_id, slot)
                    for player_id, (on, slot) in where.items()
                    if on == receiving and player_id not in moving
                ],
                [
                    seated(player_id, BENCH_SLOT)
                    for player_id, to in moving.items()
                    if to == receiving
                ],
                starting_slots=reads.league.roster.starting_slot_counts,
            )
            seats.update((arrival.player_id, arrival.slot) for arrival in arrivals)
        for week in weeks[weeks.index(landing) :]:
            for player_id, team_id in moving.items():
                placed[(player_id, week)] = (team_id, seats.get(player_id, BENCH_SLOT))
    return placed


def _rosters(
    reads: SeasonReads, overrides: Overrides
) -> dict[int, list[tuple[Player, int, int]]]:
    """Each week's players, with the team each is on and the lineup slot he
    holds there. Trades land first, and a player a set roster moves starts on
    his new team's bench."""
    as_read = {
        entry.player.player_id: (entry.player, roster.team_id, entry.lineup_slot_id)
        for roster in reads.rosters
        for entry in roster.entries
    }
    placed = _traded(reads, overrides, as_read)
    held: dict[int, list[tuple[Player, int, int]]] = {}
    for week in played_out_weeks(reads.schedule):
        held[week] = []
        for player_id, (player, team_id, slot) in as_read.items():
            base, seat = placed.get((player_id, week), (team_id, slot))
            on = overrides.rosters.get((player_id, week), base)
            if on == base or _move_waits(reads, player, week):
                if base is not None:
                    held[week].append((player, base, seat))
            elif on is not None:
                held[week].append((player, on, BENCH_SLOT))
    unrostered = {player.player_id: player for player in reads.unrostered}
    for (player_id, week), on in pickups(reads.rosters, overrides.rosters).items():
        joining = unrostered.get(player_id)
        if joining is None:
            raise ValueError(f"ESPN returned no player {player_id}")
        if not _move_waits(reads, joining, week):
            held[week].append((joining, on, BENCH_SLOT))
    return held


def absence(
    nfl: NflSeasonSchedule,
    player: Player,
    health: Health | None,
    *,
    week: int,
    current: int,
    now: datetime,
) -> tuple[bool, float | None]:
    """Whether he is ruled out of his club's game that week, and his chance of
    missing it, which is nothing once it has kicked off."""
    if health is not None:
        chance = miss_chances(
            nfl, player, health, [week], current=current, now=now
        ).get(week)
        if chance is not None:
            return chance >= 1.0, chance
        if health.since == week:
            return True, None
    # A designation speaks to this week, and a later week ESPN expects him to
    # miss already carries no projection.
    status = espn_availability(player, observed_at=now).status
    return (
        week == current and espn_participation(status) is Participation.EXCLUDED,
        None,
    )


def _participation(
    reads: SeasonReads, overrides: Overrides, player: Player, week: int
) -> tuple[PlayerGame | None, Sits | None, float | None]:
    nfl = reads.nfl
    current = reads.league.current_scoring_period
    key = player.player_id, week
    # ESPN's lock flag speaks to this week.
    game = player_game(
        nfl,
        player,
        scoring_period=week,
        locked=week == current and player.lineup_locked,
    )
    plays = overrides.plays.get(key)
    ruled_out, chance = False, None
    if plays is None:
        ruled_out, chance = absence(
            nfl,
            player,
            reads.health.get(player.player_id),
            week=week,
            current=current,
            now=reads.now,
        )
    sits: Sits | None = None
    if game is None:
        sits = "no game"
    elif plays is False:
        sits = "set"
    elif ruled_out:
        sits = "ruled out"
    return game, sits, chance


def _players(reads: SeasonReads, overrides: Overrides) -> tuple[PlayerWeek, ...]:
    league, nfl = reads.league, reads.nfl
    current = league.current_scoring_period
    rules = {**scoring(league.scoring_rules), **overrides.scoring}
    now_lines = {
        player.player_id: player.pregame_projection(
            season=league.season, scoring_period=current
        )
        for player in reads.unrostered
    } | {
        entry.player.player_id: entry.projection
        for roster in reads.rosters
        for entry in roster.entries
    }
    later = {player.player_id: player for player in reads.figures}

    def points(player: Player, stats: Mapping[int, float]) -> float:
        # Live and recorded projections can list the same stats in different
        # orders. Add them in the same order so they yield identical inputs.
        return league_points(
            dict(sorted(stats.items())), rules, player.default_position_id
        )

    def projected(player: Player, week: int) -> float:
        if week == current:
            line = now_lines.get(player.player_id)
        elif (read := later.get(player.player_id)) is not None:
            line = read.pregame_projection(season=league.season, scoring_period=week)
        else:
            line = None
        return 0.0 if line is None else points(player, line.components)

    players = []
    for week, members in _rosters(reads, overrides).items():
        for player, team_id, slot in members:
            key = (player.player_id, week)
            game, sits, chance = _participation(reads, overrides, player, week)
            plays = overrides.plays.get(key)
            health = reads.health.get(player.player_id)
            fixture = nfl.team_week(player.pro_team_id, week).game
            projection = overrides.projections.get(key)
            figure = projected(player, week)
            # ESPN also pulls the weeks of a healthy player who loses his job, and
            # those stay at nothing.
            hurt = health is not None and health.absence is not None
            if (plays or (hurt and chance is not None)) and (
                line := reads.if_plays.get(key)
            ) is not None:
                before = points(player, line)
                if pulled(figure, before):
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
                    sit_chance=0.0 if sits else chance or 0.0,
                )
            )
    return tuple(players)


def _candidates(
    reads: SeasonReads, roster: Sequence[PlayerWeek], named: frozenset[int] | None
) -> list[Candidate]:
    seats = reads.league.roster.starting_slot_counts
    locks = player_locks(
        {player.player.player_id: player.game for player in roster}, now=reads.now
    )
    candidates = []
    for player in roster:
        player_id = player.player.player_id
        locked = locks[player_id].state is LockState.LOCKED
        if player.game is None or player.position is None:
            continue
        if locked:
            slots = frozenset({player.slot}) & seats.keys()
        elif named is None or player_id in named:
            slots = frozenset(player.player.eligible_slots) & seats.keys()
        else:
            slots = frozenset()
        if slots:
            candidates.append(
                Candidate(
                    player_id=player_id,
                    slots=frozenset(slots),
                    starter=player.starter(),
                    sits=1.0 if player.sits and not locked else player.sit_chance,
                    locked=locked,
                )
            )
    return candidates


def _week_score(
    reads: SeasonReads,
    week: int,
    roster: Sequence[PlayerWeek],
    starters: Sequence[PlayerWeek],
    named: frozenset[int] | None,
) -> TeamScore:
    """A team's score in one week, over who of its players plays, from only the
    players `named` where its lineup is set."""
    planned = [player.starter() for player in starters]
    if not any(player.sit_chance for player in roster):
        return lineup_score(planned)
    seats = reads.league.roster.starting_slot_counts
    candidates = _candidates(reads, roster, named)
    return _uncertain(tuple(candidates), tuple(seats.items()), week)


@lru_cache(maxsize=1024)
def _uncertain(
    candidates: tuple[Candidate, ...], seats: tuple[tuple[int, int], ...], week: int
) -> TeamScore:
    return uncertain_week(candidates, dict(seats), week=week, seed=SEASON_SEED)


@lru_cache(maxsize=1024)
def _starters(
    candidates: tuple[LineupCandidate, ...],
    seats: tuple[tuple[int, int], ...],
    locked_through: datetime,
) -> tuple[int, ...]:
    best = optimize_current_lineup(
        candidates, starting_slots=dict(seats), now=locked_through
    )
    return tuple(placement.player_id for placement in best.placements)


def _named(
    overrides: Overrides,
    team: int,
    week: int,
    roster: Sequence[PlayerWeek],
    starting: Mapping[int, int],
) -> frozenset[int] | None:
    key = (team, week)
    if key in overrides.lineups and overrides.lineups[key] is None:
        return frozenset(p.player.player_id for p in roster if p.slot in starting)
    return overrides.lineups.get(key)


def _by_team_week(
    players: Sequence[PlayerWeek],
) -> dict[tuple[int, int], list[PlayerWeek]]:
    held: dict[tuple[int, int], list[PlayerWeek]] = {}
    for player in players:
        held.setdefault((player.team_id, player.week), []).append(player)
    return held


def _lineups(
    reads: SeasonReads, players: Sequence[PlayerWeek], overrides: Overrides
) -> tuple[TeamWeek, ...]:
    """The lineup each team plans on in each week, from only the players named
    where its lineup is set: the best from whoever is likely to play, with
    anyone else counting for no more than the chance he does."""
    held = _by_team_week(players)
    starting = reads.league.roster.starting_slot_counts
    lineups = []
    for week in played_out_weeks(reads.schedule):
        for team in reads.teams:
            roster = sorted(
                held.get((team.team_id, week), []), key=lambda p: p.player.player_id
            )
            named = _named(overrides, team.team_id, week, roster, starting)
            # The optimizer refuses a roster with nobody on it.
            if not roster:
                lineups.append(
                    TeamWeek(
                        team.team_id, week, (), lineup_score(()), set=named is not None
                    )
                )
                continue
            candidates = tuple(
                LineupCandidate(
                    player_id=player.player.player_id,
                    eligible_slots=frozenset(player.player.eligible_slots),
                    slot=player.slot,
                    game=player.game,
                    projection=player.projection
                    * (1.0 if player.sit_chance < 0.5 else 1.0 - player.sit_chance),
                    ruled_out=player.sits in ("ruled out", "set")
                    or (named is not None and player.player.player_id not in named),
                )
                for player in roster
            )
            # The optimizer uses the clock only to compare it with kickoffs.
            through = max(
                (
                    one.game.kickoff
                    for one in candidates
                    if one.game and one.game.kickoff and one.game.kickoff <= reads.now
                ),
                default=datetime.min.replace(tzinfo=reads.now.tzinfo),
            )
            ids = _starters(candidates, tuple(starting.items()), through)
            by_id = {player.player.player_id: player for player in roster}
            starters = tuple(by_id[player_id] for player_id in ids)
            lineups.append(
                TeamWeek(
                    team.team_id,
                    week,
                    starters,
                    _week_score(reads, week, roster, starters, named),
                    set=named is not None,
                )
            )
    return tuple(lineups)


def _scores(
    reads: SeasonReads, lineups: Sequence[TeamWeek]
) -> dict[tuple[int, int], TeamScore]:
    schedule = reads.schedule
    by_week = {(one.team_id, one.week): one.score for one in lineups}
    scores = {}
    for period in schedule.matchup_periods():
        if period < schedule.current_matchup_period:
            continue
        for team in reads.teams:
            scores[(period, team.team_id)] = matchup_score(
                by_week[(team.team_id, week)]
                for week in schedule.scoring_periods[period]
            )
    return scores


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
    # A league created partway through a season keeps its earlier matchups on
    # the schedule, never scored, and ESPN leaves them out of every record.
    before = {
        period
        for period, weeks in schedule.scoring_periods.items()
        if max(weeks) < reads.league.first_scoring_period
    }
    played: list[Result] = []
    playoff_results: list[Result] = []
    to_play: list[Fixture] = []
    for matchup in schedule.matchups:
        away = matchup.away
        if away is None or matchup.matchup_period in before:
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
        if matchup.away is not None and matchup.matchup_period not in before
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
