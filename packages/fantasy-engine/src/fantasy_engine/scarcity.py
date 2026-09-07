"""What a position costs to replace here, and whether a team can field it.

Scarcity is a property of a player, a team and a week together. The pool half
prices what is freely available, so a rostered player is worth what he beats
that by. The roster half counts who a team can legally start against how many
starts the lineup demands, which is the half that says whether a shortage is
actionable at all.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .eligibility import build_slot_graph
from .locks import LockState, PlayerGame, player_locks
from .position import Position

FORMULA_VERSION = "scarcity/1"
"""Bumped where a formula here changes, so a stored result says which one
produced it."""

NEAR_MISS = 1
"""The shallowest surplus still worth showing: one deep, which a single
absence turns into a deficit. Coverage below it is the deficit itself."""

SURPLUS_FLOOR = 3
"""Spare startable players from which a position is worth trading from. Below
it a team is merely comfortable, which tells a counterparty nothing."""

SURVEY_ROW_CAP = 300
"""What one answer carries. The grid is cheap to compute and what this bounds
is the model's context, so it clears a full-sized league over the default
horizon and binds only where a caller asks for a longer one."""


@dataclass(frozen=True, slots=True)
class AvailablePlayer:
    """One player nobody holds, carrying what he is priced on."""

    player_id: int
    position: Position
    projection: float
    """ESPN's projection for the period in question. A player it publishes none
    for prices nothing and is not in the pool at all."""


@dataclass(frozen=True, slots=True)
class PositionMarket:
    """What one position costs to replace off the wire."""

    position: Position
    replacement_baseline: float
    outlier_gap: float | None
    """What the best available beats the second best by, and nothing where the
    pool carries one player at the position. A large gap says the baseline
    falls away the moment somebody takes him; it is not on its own a reason to
    act."""

    pool_size: int


@dataclass(frozen=True, slots=True)
class PoolValue:
    player_id: int
    position: Position
    projection: float
    value_over_replacement: float
    """What he beats his position's replacement baseline by. Priced against the
    best available at the position, so the best available is himself the
    baseline and sits at zero and everyone behind him is negative."""


@dataclass(frozen=True, slots=True)
class PoolRanking:
    entries: tuple[PoolValue, ...]
    markets: tuple[PositionMarket, ...]
    """Only the positions the pool carries a projected player at."""

    pool_size: int


@dataclass(frozen=True, slots=True)
class CoveragePlayer:
    """One rostered player, as the weeks ahead find him."""

    player_id: int
    position: Position
    eligible_slots: frozenset[int]
    slot: int
    """Where he sits now. A started player stays covered once his game begins
    and a benched one cannot be brought in, so the seat he holds decides what
    a lock does to him."""

    games: Mapping[int, PlayerGame | None]
    """The game each period is read from, and nothing for a period his club
    does not play. A period this leaves out is one the schedule has not
    published, which is not a week off and does not hold him out."""

    ruled_out: frozenset[int]
    """Periods a published designation rules him out of. A forecast is not one
    of them: questionable and doubtful say a club has not decided."""


@dataclass(frozen=True, slots=True)
class PositionCoverage:
    """One cell of the grid: what a team can start at a position in a week."""

    team_id: int
    position: Position
    scoring_period: int
    startable: int
    required: int
    players: tuple[int, ...]
    """Who was counted, so a thin cell names the players it is thin on."""

    @property
    def coverage(self) -> int:
        """Negative where the team cannot legally fill its required starts."""
        return self.startable - self.required


@dataclass(frozen=True, slots=True)
class SurveySelection:
    """The grid as it is worth showing, and what showing it left out."""

    rows: tuple[PositionCoverage, ...]
    grid_size: int
    omitted: int
    """Cells in the uninformative middle between the two tails."""

    truncated: int
    """Cells the cap dropped, which a shorter horizon is what recovers."""


def rank_available_players(pool: Sequence[AvailablePlayer]) -> PoolRanking:
    """Price every available player against the best one left at his position.

    Replacement at a position is what the wire still holds there, so what a
    player is worth here is what he beats that by. The whole pool is priced at
    once rather than a page of it: a baseline read off a slice is the best
    player that slice happened to carry.

    The ordering is by that value, so each position's best sits at zero and the
    rest of the pool is ordered by how far it has fallen behind its own
    position. It does not rank those leaders against each other; the outlier
    gap beside each market is what says how far clear one of them is.
    """
    markets = []
    baselines: dict[Position, float] = {}
    for position in Position:
        points = sorted(
            (player.projection for player in pool if player.position is position),
            reverse=True,
        )
        if not points:
            continue
        baselines[position] = points[0]
        markets.append(
            PositionMarket(
                position=position,
                replacement_baseline=points[0],
                outlier_gap=points[0] - points[1] if len(points) > 1 else None,
                pool_size=len(points),
            )
        )
    valued = [
        PoolValue(
            player_id=player.player_id,
            position=player.position,
            projection=player.projection,
            value_over_replacement=player.projection - baselines[player.position],
        )
        for player in pool
    ]
    return PoolRanking(
        entries=tuple(
            sorted(
                valued,
                key=lambda value: (
                    -value.value_over_replacement,
                    -value.projection,
                    value.player_id,
                ),
            )
        ),
        markets=tuple(markets),
        pool_size=len(pool),
    )


def required_starts(
    players: Sequence[CoveragePlayer], *, starting_slots: Mapping[int, int]
) -> dict[Position, int]:
    """How many of each position a legal lineup demands.

    Which positions a seat admits is read from the players eligible for it
    rather than from the seat's own id, so a seat several positions can fill is
    required at none of them: a flex is covered by whoever a position has
    spare, and counting it against every one of them would demand the same
    player three times. Read the whole league's players rather than one team's,
    since a seat looks dedicated wherever the roster in front of it happens to
    carry a single position.

    A seat nobody here is eligible for is required at no position and reported
    at none.
    """
    graph = build_slot_graph(
        {player.player_id: player.eligible_slots for player in players},
        starting_slots=starting_slots,
    )
    positions = {player.player_id: player.position for player in players}
    admits: dict[int, set[Position]] = {slot: set() for slot in graph.seats}
    for player_id, slots in graph.slots_by_player.items():
        for slot in slots:
            admits[slot].add(positions[player_id])
    required = dict.fromkeys(Position, 0)
    for slot, seated in admits.items():
        if len(seated) == 1:
            required[next(iter(seated))] += graph.seats[slot]
    return required


def team_coverage(
    players: Sequence[CoveragePlayer],
    *,
    team_id: int,
    starting_slots: Mapping[int, int],
    required: Mapping[Position, int],
    periods: Sequence[int],
    current_period: int,
    now: datetime,
) -> tuple[PositionCoverage, ...]:
    """Count who this team can legally start at each position, week by week.

    A player is startable in a period when the lineup has a seat his
    eligibility reaches, his club plays, no designation rules him out, and no
    lock has already settled where he sits. Only `current_period` can be
    locked, a later kickoff being ahead of every reading of it.

    `required` comes from `required_starts` over the whole league, so every
    team's cells are counted against the same lineup. `now` is compared against
    the kickoffs directly, so all of them are aware or all are naive.

    Every position the league requires a start at is reported, whether or not
    this team holds anybody there: a position it holds nobody at is exactly the
    deficit worth seeing.
    """
    graph = build_slot_graph(
        {player.player_id: player.eligible_slots for player in players},
        starting_slots=starting_slots,
    )
    locks = player_locks(
        {
            player.player_id: player.games.get(current_period)
            for player in players
            if current_period in player.games
        },
        now=now,
    )

    def startable(player: CoveragePlayer, period: int) -> bool:
        if not graph.slots_by_player[player.player_id]:
            return False
        if period in player.ruled_out:
            return False
        if period in player.games and player.games[period] is None:
            return False
        lock = locks.get(player.player_id)
        if period == current_period and lock is not None:
            return lock.state is not LockState.LOCKED or player.slot in graph.seats
        return True

    positions = sorted(
        {player.position for player in players}
        | {position for position, seats in required.items() if seats},
        key=lambda position: position.value,
    )
    ordered = sorted(players, key=lambda player: player.player_id)
    grid = []
    for period in periods:
        for position in positions:
            counted = tuple(
                player.player_id
                for player in ordered
                if player.position is position and startable(player, period)
            )
            grid.append(
                PositionCoverage(
                    team_id=team_id,
                    position=position,
                    scoring_period=period,
                    startable=len(counted),
                    required=required.get(position, 0),
                    players=counted,
                )
            )
    return tuple(grid)


def select_survey_rows(
    grid: Sequence[PositionCoverage], *, cap: int = SURVEY_ROW_CAP
) -> SurveySelection:
    """Keep both tails of the grid and drop the middle.

    A team that cannot fill its starts and a team with players to spare are
    each half of the same trade, so a deficit-only survey answers half of what
    the grid was computed for. What is dropped is the comfortable middle, which
    carries no information either way.

    Within the cap every deficit outranks every surplus, and each tail is
    then ordered by how far past its own threshold a row sits. Surplus is
    unbounded above where a deficit is not, so ranking the two on one distance
    would spend the answer on comfortable teams and drop the lineups that
    cannot be filled.
    """
    kept = [
        row
        for row in grid
        if row.coverage <= NEAR_MISS or row.coverage >= SURPLUS_FLOOR
    ]

    def severity(row: PositionCoverage) -> tuple[int, int, int, str, int]:
        short = row.coverage <= NEAR_MISS
        past = NEAR_MISS - row.coverage if short else row.coverage - SURPLUS_FLOOR
        return (
            0 if short else 1,
            -past,
            row.team_id,
            row.position.value,
            row.scoring_period,
        )

    ordered = sorted(kept, key=severity)
    return SurveySelection(
        rows=tuple(ordered[:cap]),
        grid_size=len(grid),
        omitted=len(grid) - len(kept),
        truncated=max(len(kept) - cap, 0),
    )
