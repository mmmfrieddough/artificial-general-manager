"""What a roster gives up by parting with a player, and what a trade leaves
both sides holding.

Only the lineup scores, so what a player is worth to the team holding him is
what its best lineup loses without him, and what an exchange is worth to a side
is the lineup it leaves that side against the one that side has now. A player
is priced over the period in play, and a trade over it and over every week left
in the league's season, each week's lineup solved on its own.

A trade is answered over the weeks after it in players as well: whether each
side can still field a legal lineup at every position it has to. A package that
wins the week it is made can be the one that empties a position in the next.
"""

from collections import Counter
from collections.abc import Container, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum, auto
from operator import attrgetter

from .draft_recap import RosterPlayer, weekly_lineup_points
from .eligibility import build_slot_graph
from .lineups import LineupPlayer
from .locks import (
    BindingDeadline,
    LockState,
    PlayerGame,
    PlayerLock,
    binding_deadline,
    player_locks,
)
from .optimizer import LineupCandidate, OptimalLineup, optimize_current_lineup
from .position import Position, PositionExcess, positions_over
from .scarcity import CoveragePlayer, team_coverage


@dataclass(frozen=True, slots=True)
class PlayerCost:
    """What one player is worth to the roster holding him."""

    player_id: int
    cost: float
    """Points the best lineup loses without him.

    Zero is a player the lineup does not miss, somebody left filling the seat
    he would have taken. Negative is a seat worth more to somebody else, which
    is what a locked player holding one costs the roster around him."""


@dataclass(frozen=True, slots=True)
class RosterSurplus:
    lineup: OptimalLineup
    """The best lineup this roster can still be set to, which every cost is
    measured against."""

    players: tuple[PlayerCost, ...]
    """Everyone on the roster, in the order they were given. Ranking them is a
    judgement about purpose as much as about points, so nothing here is ordered
    by the cost."""


def calculate_roster_surplus(
    players: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> RosterSurplus:
    """Price what this roster gives up by parting with each player on it.

    `players` is the roster, injured reserve out, `starting_slots` the
    league's slot counts with the bench and injured reserve out, and `now` the
    instant the kickoffs are read against, so all of them are aware or all are
    naive.

    Each player is priced by solving the lineup again without him, so what he
    is worth is the seat he takes rather than the points beside his name.
    """
    if len(players) < 2:
        raise ValueError("a roster of one prices him against no lineup at all")
    lineup = optimize_current_lineup(players, starting_slots=starting_slots, now=now)
    costs = []
    for player in players:
        without = optimize_current_lineup(
            [other for other in players if other.player_id != player.player_id],
            starting_slots=starting_slots,
            now=now,
        )
        costs.append(
            PlayerCost(
                player_id=player.player_id,
                cost=lineup.total_points - without.total_points,
            )
        )
    return RosterSurplus(lineup=lineup, players=tuple(costs))


@dataclass(frozen=True, slots=True)
class TradedPlayer:
    """One player a trade names, as the trade finds him."""

    player_id: int
    held_by: int | None
    """The team holding him, and nothing where nobody does."""

    game: PlayerGame | None
    """The game his lock is read from, or nothing where nothing locks him in
    the period. A trade locks separately from a roster move, so the flag
    carried here is the platform's flag for the move this trade makes of him:
    its trade flag for one the sides exchange, its roster flag for one a side
    adds or drops beside the exchange."""


@dataclass(frozen=True, slots=True)
class Horizon:
    """The weeks a coverage answer runs over, and what filling a lineup across
    them demands."""

    periods: tuple[int, ...]
    current_period: int
    required: Mapping[Position, int]
    """Starts the league's lineup demands at each position, read over every
    roster in it rather than over one, since a seat looks dedicated wherever
    the roster in front of it carries a single position."""

    arriving: tuple[CoveragePlayer, ...]
    """Everyone the trade puts on a roster, as the weeks ahead find him. A
    player at a position the league does not field is absent, since the grid
    counts nobody there either."""


@dataclass(frozen=True, slots=True)
class CoverageChange:
    """One position and week the trade changes what a side can start in."""

    position: Position
    scoring_period: int
    required: int
    before: int
    after: int
    """Players this side could legally start there. Below `required` it cannot
    fill the lineup at this position that week, whatever the points say."""


@dataclass(frozen=True, slots=True)
class TradeTeam:
    """One side of a trade: the roster it brings and what it gives up."""

    team_id: int
    players: tuple[LineupCandidate, ...]
    """Its roster as the trade finds it, injured reserve out."""

    coverage: tuple[CoveragePlayer, ...]
    """The same roster as the weeks ahead find it."""

    season: tuple[RosterPlayer, ...]
    """The same roster week by week over the rest of the season, injured
    reserve included, since a player there can return to start in it."""

    sends: frozenset[int] = frozenset()
    drops: frozenset[int] = frozenset()
    """Given up to make room rather than to the other side."""

    adds: frozenset[int] = frozenset()
    """Taken on from outside the trade, which is what fills a place the
    exchange leaves open."""


class TradeFault(StrEnum):
    """One way a trade cannot be made from where the two rosters stand."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    NOT_HELD = auto()
    """Sent or dropped by a side that does not hold him."""

    NOT_AVAILABLE = auto()
    """Added, and a team holds him. Taking a player off a roster is the trade
    rather than an acquisition beside it."""

    NAMED_TWICE = auto()
    """In two of one side's moves at once: sent and dropped, sent and added,
    or added and dropped."""

    LOCKED = auto()
    """His move has closed, so the trade cannot carry him."""

    OVER_ROSTER_LIMIT = auto()
    """More players arriving on one side than it has places for once what it
    gives up is counted."""

    OVER_POSITION_LIMIT = auto()
    """One side would hold more players of a position than the league allows.
    ESPN judges the whole roster a side would be left with, so a side already
    over at one position is refused a trade at any other."""

    PAST_DEADLINE = auto()
    """The league has stopped accepting trades."""


@dataclass(frozen=True, slots=True)
class TradeProblem:
    fault: TradeFault
    team_id: int | None
    """Nothing where the fault is the trade's rather than one side's."""

    player_id: int | None
    """Nothing where the fault is a roster's rather than a player's."""

    position: Position | None = None
    """The position over its limit, and nothing under any other fault."""


UNPRICEABLE = frozenset(
    {TradeFault.NOT_HELD, TradeFault.NOT_AVAILABLE, TradeFault.NAMED_TWICE}
)
"""Faults that leave no roster to price: each names a move no transaction can
make. Every other fault stops the offer being made as it stands, and the
rosters it would leave are still worth reading."""


@dataclass(frozen=True, slots=True)
class TradeCheck:
    legal: bool
    problems: tuple[TradeProblem, ...]
    deadline: BindingDeadline
    """Read over the players the trade moves, both sides together, since one
    side's lock ends the whole exchange. A player the sides exchange counts at
    his kickoff less the league's review window."""

    held_by_kickoff: tuple[int, ...]
    """Players the sides exchange whose game this period has kicked off, or
    kicks off before the league's review of a trade accepted now would end.
    ESPN still takes the offer and holds it until the period's games are over,
    so a trade naming any of them changes nothing this period and no kickoff
    binds the players it exchanges."""


@dataclass(frozen=True, slots=True)
class WeekGain:
    scoring_period: int
    adjusted: float
    """On each player's projection discounted by his position's measured rate
    of games missed."""

    raw: float
    """On ESPN's projections as published."""


@dataclass(frozen=True, slots=True)
class SeasonGain:
    """What a trade is worth to one side in the weeks after this one: the best
    lineup in each, the bench behind it included, on the roster the trade
    leaves against the roster it has."""

    adjusted: float
    raw: float
    weeks: tuple[WeekGain, ...]


@dataclass(frozen=True, slots=True)
class TeamOutcome:
    """One side of a trade, and the roster it would leave that side holding."""

    team_id: int
    open_spots: int
    """Roster places holding nobody as this side stands, injured reserve out
    of both the places and the players in them."""

    open_spots_after: int
    """The same count once the trade lands. Negative where what arrives does
    not fit, and its size is then the drops this side is still missing."""

    current: OptimalLineup
    """The best lineup this side can set now, which is what the trade is
    priced against."""

    lineup: OptimalLineup | None
    """The best lineup the resulting roster could be set to this period,
    `current` where the trade lands after it, and nothing where a fault leaves
    no roster to price."""

    gain: float | None
    """What the trade is worth to this side this period, zero where it lands
    after it, and nothing where a fault leaves no roster to price."""

    season: SeasonGain | None
    """What it is worth in the weeks after this one, and nothing where none is
    left or a fault leaves no roster to price."""

    coverage: tuple[CoverageChange, ...]
    """Only the positions and weeks the trade changes what this side can
    start in, and empty where a fault leaves no roster to price. Everywhere
    else it leaves the side exactly as it was."""


@dataclass(frozen=True, slots=True)
class TradeEvaluation:
    check: TradeCheck
    teams: tuple[TeamOutcome, ...]
    """Both sides, in the order they were given."""


def evaluate_trade(
    teams: Sequence[TradeTeam],
    *,
    named: Sequence[TradedPlayer],
    arrivals: Sequence[LineupCandidate],
    season_arrivals: Sequence[RosterPlayer],
    season_periods: Sequence[int],
    horizon: Horizon,
    starting_slots: Mapping[int, int],
    capacity: int,
    position_limits: Mapping[Position, int],
    review: timedelta,
    now: datetime,
    trades_close: datetime,
) -> TradeEvaluation:
    """Price one trade on both rosters it changes.

    `teams` is the two sides, `named` the facts for every player either side
    sends, drops or adds, and `arrivals` the figures for each of them on the
    bench, which is where a player added beside the trade lands and where one
    the trade brings starts from before he is seated. `season_arrivals` is the
    same players week by week over `season_periods`, the weeks after this one
    to the league's last. `capacity` is how many places a roster carries,
    `position_limits` the most of each position a roster may hold, a position
    it leaves out having none, `review` how long the league reviews an accepted
    trade, and `trades_close` the instant the league stops accepting trades,
    compared against `now` directly, so both are aware or both are naive.

    Each side is answered on the roster it would be left holding: the best
    lineup that roster can be set to, and what that lineup is projected for
    against the best one that side can set now. The two are compared on
    `total_points`, their whole projected totals, rather than on the seat-level
    figures beside them, which cover what a decision can still reach and so
    cover different seats on each roster.

    The weeks after this one are priced the same way, each week's best lineup
    solved on its own so a bye or an absence is filled by whoever would start
    in its place. Coverage counts players rather than points over `horizon`,
    which says which weeks and what a lineup demands across them, and each side
    reports only the cells the trade moves.

    A trade naming a player whose game kicks off before a review starting now
    would end, or has already, waits for the period's end, so it is priced as
    changing nothing this period and its coverage starts the week after.

    A trade is one transaction, so a fault leaving no roster to price on either
    side leaves both sides unpriced. Every other fault is reported beside the
    figures. Nothing here weighs one side's gain against the other's: a trade
    improving both is ordinary.

    A trade naming a player `named` carries no facts for is refused, and so is
    one naming a player a side holds outside the roster it brought, injured
    reserve being the ordinary reason.
    """
    if len(teams) != 2:
        raise ValueError(f"a trade has two sides, not {len(teams)}")
    first, second = teams
    if first.team_id == second.team_id:
        raise ValueError(f"team {first.team_id} is on both sides of the trade")
    if not first.sends and not second.sends:
        raise ValueError("neither side sends a player, so nothing is traded")
    facts = {player.player_id: player for player in named}
    if len(facts) != len(named):
        raise ValueError("a player named twice among the trade's facts")
    moved = {
        player_id for team in teams for player_id in team.sends | team.drops | team.adds
    }
    if not moved <= facts.keys():
        raise ValueError(
            f"no facts for players the trade names: {sorted(moved - facts.keys())}"
        )
    for team in teams:
        holds = {player.player_id for player in team.players}
        elsewhere = sorted(
            player_id
            for player_id in moved
            if facts[player_id].held_by == team.team_id and player_id not in holds
        )
        if elsewhere:
            raise ValueError(
                f"team {team.team_id} holds {elsewhere} outside the roster it "
                "brought, injured reserve being the ordinary reason, and what "
                "a reserve place becomes on the other roster is not read here"
            )

    exchanged = first.sends | second.sends
    exchanged_games = {player_id: facts[player_id].game for player_id in exchanged}
    games = {player_id: facts[player_id].game for player_id in moved} | landing_games(
        exchanged_games, review=review
    )
    held = held_by_kickoff(exchanged_games, review=review, now=now)
    if held:
        # A trade already waiting for the period's end has no kickoff left to
        # beat, so only ESPN's own flag locks a player it exchanges.
        games |= {
            player_id: None
            for player_id in exchanged
            if (game := games[player_id]) is not None and not game.reported_locked
        }
    locks = player_locks(games, now=now)
    sides = ((first, second), (second, first))
    left = {
        team.team_id: _places_left(team, other, facts, capacity=capacity)
        for team, other in sides
    }
    positions = {
        player.player_id: player.position
        for player in (*first.coverage, *second.coverage, *horizon.arriving)
    }
    over = {
        team.team_id: _positions_over(
            team, other, facts, positions, limits=position_limits
        )
        for team, other in sides
    }
    check = _check(
        teams,
        facts,
        left,
        over,
        locks,
        held_by_kickoff=held,
        now=now,
        trades_close=trades_close,
    )
    priced = not any(problem.fault in UNPRICEABLE for problem in check.problems)

    pool = {player.player_id: player for player in arrivals}
    seasons = {player.player_id: player for player in season_arrivals}
    covering = {player.player_id: player for player in horizon.arriving}
    # Both sides are checked before either is priced, so a call short of a
    # figure is refused without the lineup search behind the rest being spent.
    if priced:
        for team, other in sides:
            short = (other.sends | team.adds) - (pool.keys() & seasons.keys())
            if short:
                raise ValueError(
                    f"the trade supplies no figures for players team "
                    f"{team.team_id} receives: {sorted(short)}"
                )
    coverage_periods = horizon.periods
    if held:
        coverage_periods = tuple(
            period for period in horizon.periods if period > horizon.current_period
        )

    outcomes = []
    for team, other in sides:
        current = optimize_current_lineup(
            team.players, starting_slots=starting_slots, now=now
        )
        lineup, gain, season = None, None, None
        coverage: tuple[CoverageChange, ...] = ()
        if priced:
            gone = team.sends | team.drops
            # The platform seats arrivals in the order the offer lists them.
            # No offer exists while a trade is only priced, so id order stands in.
            arriving = sorted(other.sends)
            added = sorted(team.adds)
            if held:
                lineup = current
                gain = 0.0
            else:
                lineup, gain = price_exchange(
                    team.players,
                    current.total_points,
                    gone=gone,
                    arriving=[pool[player_id] for player_id in arriving],
                    added=[pool[player_id] for player_id in added],
                    starting_slots=starting_slots,
                    now=now,
                )
            season = _season_gain(
                team.season,
                [player for player in team.season if player.player_id not in gone]
                + [seasons[player_id] for player_id in arriving + added],
                periods=season_periods,
                starting_slots=starting_slots,
            )
            coverage = _coverage_changes(
                team,
                [player for player in team.coverage if player.player_id not in gone]
                + [
                    covering[player_id]
                    for player_id in arriving + added
                    if player_id in covering
                ],
                replace(horizon, periods=coverage_periods),
                starting_slots=starting_slots,
                now=now,
            )
        outcomes.append(
            TeamOutcome(
                team_id=team.team_id,
                open_spots=capacity - len(team.players),
                open_spots_after=left[team.team_id],
                current=current,
                lineup=lineup,
                gain=gain,
                season=season,
                coverage=coverage,
            )
        )
    return TradeEvaluation(check=check, teams=tuple(outcomes))


def held_by_kickoff(
    games: Mapping[int, PlayerGame | None], *, review: timedelta, now: datetime
) -> tuple[int, ...]:
    """The players a trade exchanges whose game this period has kicked off, or
    kicks off before the review of the trade accepted at `now` would end. ESPN
    takes such a trade and holds it until the period's games are over."""
    return tuple(
        sorted(
            player_id
            for player_id, game in landing_games(games, review=review).items()
            if game is not None
            and not game.reported_locked
            and game.kickoff is not None
            and game.kickoff <= now
        )
    )


def landing_games(
    games: Mapping[int, PlayerGame | None], *, review: timedelta
) -> dict[int, PlayerGame | None]:
    """Each exchanged player's game with its kickoff moved earlier by the
    league's review window, which is the last moment a trade carrying him can
    be accepted and still land this period."""
    return {
        player_id: (
            game
            if game is None or game.kickoff is None
            else replace(game, kickoff=game.kickoff - review)
        )
        for player_id, game in games.items()
    }


def _season_gain(
    before: Sequence[RosterPlayer],
    after: Sequence[RosterPlayer],
    *,
    periods: Sequence[int],
    starting_slots: Mapping[int, int],
) -> SeasonGain | None:
    if not periods:
        return None

    def worth(players: Sequence[RosterPlayer], currency: str) -> dict[int, float]:
        return weekly_lineup_points(
            players,
            starting_slots=starting_slots,
            weeks=periods,
            points=attrgetter(currency),
        )

    adjusted_before = worth(before, "adjusted_points")
    adjusted_after = worth(after, "adjusted_points")
    raw_before, raw_after = worth(before, "raw_points"), worth(after, "raw_points")
    weeks = tuple(
        WeekGain(
            scoring_period=period,
            adjusted=adjusted_after[period] - adjusted_before[period],
            raw=raw_after[period] - raw_before[period],
        )
        for period in periods
    )
    return SeasonGain(
        adjusted=sum(week.adjusted for week in weeks),
        raw=sum(week.raw for week in weeks),
        weeks=weeks,
    )


def price_exchange(
    players: Sequence[LineupCandidate],
    current: float,
    *,
    gone: Container[int],
    arriving: Sequence[LineupCandidate],
    added: Sequence[LineupCandidate] = (),
    starting_slots: Mapping[int, int],
    now: datetime,
) -> tuple[OptimalLineup, float]:
    """The best lineup an exchange leaves this side, and what it gains by it.

    `arriving` is who the trade brings, in the order they are seated, and
    `added` who joins beside it from outside. `current` is what the best lineup
    this side can set now is projected for. Both are read on `total_points`,
    the whole projected total, rather than on the seat-level figures beside it,
    which cover what a decision can still reach and so cover different seats on
    each roster.
    """
    staying = [player for player in players if player.player_id not in gone]
    lineup = optimize_current_lineup(
        [
            *staying,
            *seat_arrivals(staying, arriving, starting_slots=starting_slots),
            *added,
        ],
        starting_slots=starting_slots,
        now=now,
    )
    return lineup, lineup.total_points - current


def seat_arrivals[P: LineupPlayer](
    staying: Sequence[LineupPlayer],
    arriving: Sequence[P],
    *,
    starting_slots: Mapping[int, int],
) -> list[P]:
    """Where the platform puts each player a trade brings in.

    Each takes a starting slot the roster has left open and he is eligible for,
    whether the trade emptied it or it was already empty, and keeps the slot
    he arrived with, the bench, where none is. They are seated one at a time
    in the order given, so a second arrival finds the slot the first one took.
    Among open slots the lowest id is taken, which puts a receiver in an open
    WR slot ahead of an open flex as ESPN does. Where the league fields a
    narrower shared slot, such as RB/WR or WR/TE, whose id sorts below the
    position's own, the platform has not been seen choosing between them.
    """
    graph = build_slot_graph(
        {player.player_id: player.eligible_slots for player in arriving},
        starting_slots=starting_slots,
    )
    held = Counter(player.slot for player in staying)
    open_seats = {slot: count - held[slot] for slot, count in graph.seats.items()}
    seated = []
    for player in arriving:
        slot = next(
            (
                slot
                for slot in graph.slots_by_player[player.player_id]
                if open_seats[slot] > 0
            ),
            None,
        )
        if slot is not None:
            open_seats[slot] -= 1
            player = replace(player, slot=slot)
        seated.append(player)
    return seated


def _coverage_changes(
    team: TradeTeam,
    after: Sequence[CoveragePlayer],
    horizon: Horizon,
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> tuple[CoverageChange, ...]:
    """What the trade moves in this side's grid, cell by cell.

    Both grids are counted against the same required starts, so a cell only
    moves where the players this side could start there changed.
    """

    def grid(players: Sequence[CoveragePlayer]) -> dict[tuple[Position, int], int]:
        counted = team_coverage(
            players,
            team_id=team.team_id,
            starting_slots=starting_slots,
            required=horizon.required,
            periods=horizon.periods,
            current_period=horizon.current_period,
            now=now,
        )
        return {
            (cell.position, cell.scoring_period): cell.startable for cell in counted
        }

    before, ahead = grid(team.coverage), grid(after)
    return tuple(
        CoverageChange(
            position=position,
            scoring_period=period,
            required=horizon.required.get(position, 0),
            before=before.get((position, period), 0),
            after=ahead.get((position, period), 0),
        )
        for position, period in sorted(
            before.keys() | ahead.keys(), key=lambda cell: (cell[1], cell[0].value)
        )
        if before.get((position, period), 0) != ahead.get((position, period), 0)
    )


def _moves(
    team: TradeTeam, other: TradeTeam, facts: Mapping[int, TradedPlayer]
) -> tuple[list[int], list[int]]:
    """The players this side would lose and gain once the trade lands.

    Only a move the rosters support counts, so a side sending somebody it does
    not hold is short a place rather than credited with one.
    """
    leaving = [
        player_id
        for player_id in team.sends | team.drops
        if facts[player_id].held_by == team.team_id
    ]
    arriving = [
        player_id
        for player_id in other.sends
        if facts[player_id].held_by == other.team_id
    ] + [player_id for player_id in team.adds if facts[player_id].held_by is None]
    return leaving, arriving


def _places_left(
    team: TradeTeam,
    other: TradeTeam,
    facts: Mapping[int, TradedPlayer],
    *,
    capacity: int,
) -> int:
    """Places this side would hold nobody in once the trade lands."""
    leaving, arriving = _moves(team, other, facts)
    return capacity - len(team.players) + len(leaving) - len(arriving)


def _positions_over(
    team: TradeTeam,
    other: TradeTeam,
    facts: Mapping[int, TradedPlayer],
    positions: Mapping[int, Position],
    *,
    limits: Mapping[Position, int],
) -> tuple[PositionExcess, ...]:
    """The positions this side would hold over the league's limit once the
    trade lands, counted over its whole roster with injured reserve out."""
    leaving, arriving = _moves(team, other, facts)
    held = Counter(player.position for player in team.coverage)
    held.subtract(
        positions[player_id] for player_id in leaving if player_id in positions
    )
    held.update(
        positions[player_id] for player_id in arriving if player_id in positions
    )
    return positions_over(held, limits)


def _check(
    teams: Sequence[TradeTeam],
    facts: Mapping[int, TradedPlayer],
    left: Mapping[int, int],
    over: Mapping[int, tuple[PositionExcess, ...]],
    locks: Mapping[int, PlayerLock],
    *,
    held_by_kickoff: tuple[int, ...],
    now: datetime,
    trades_close: datetime,
) -> TradeCheck:
    problems: list[TradeProblem] = []
    if trades_close <= now:
        problems.append(TradeProblem(TradeFault.PAST_DEADLINE, None, None))
    for team in teams:
        problems.extend(
            TradeProblem(TradeFault.NOT_HELD, team.team_id, player_id)
            for player_id in sorted(team.sends | team.drops)
            if facts[player_id].held_by != team.team_id
        )
        problems.extend(
            TradeProblem(TradeFault.NOT_AVAILABLE, team.team_id, player_id)
            for player_id in sorted(team.adds)
            if facts[player_id].held_by is not None
        )
        problems.extend(
            TradeProblem(TradeFault.NAMED_TWICE, team.team_id, player_id)
            for player_id in sorted(
                (team.sends & team.drops)
                | (team.sends & team.adds)
                | (team.drops & team.adds)
            )
        )
        problems.extend(
            TradeProblem(TradeFault.LOCKED, team.team_id, player_id)
            for player_id in sorted(team.sends | team.drops | team.adds)
            if locks[player_id].state is LockState.LOCKED
        )
        if left[team.team_id] < 0:
            problems.append(
                TradeProblem(TradeFault.OVER_ROSTER_LIMIT, team.team_id, None)
            )
        problems.extend(
            TradeProblem(
                TradeFault.OVER_POSITION_LIMIT,
                team.team_id,
                None,
                position=excess.position,
            )
            for excess in over[team.team_id]
        )
    return TradeCheck(
        legal=not problems,
        problems=tuple(problems),
        deadline=binding_deadline(locks.values()),
        held_by_kickoff=held_by_kickoff,
    )
