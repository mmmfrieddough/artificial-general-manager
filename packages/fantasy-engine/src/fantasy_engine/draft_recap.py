"""What the completed draft says about the board, and how the rosters compare.

None of this can be computed before the draft ends, since ESPN reports no
picks at all while one is running and the whole record when it finishes. The
players the room left are the sole direct measurement of the replacement
level the board assumed, and the picks in order are the sole record of where
the owner departed from it.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache

from .availability import VACANT_SLOT_SHARE
from .draft_board import BoardEntry, ValueBoard, replacement_levels
from .eligibility import build_slot_graph
from .position import Position


@dataclass(frozen=True, slots=True)
class DraftedPick:
    """One completed pick, as the draft record reports it."""

    overall_pick_number: int
    team_id: int
    player_id: int


@dataclass(frozen=True, slots=True)
class BaselineError:
    """What the draft's leftovers say about one position's replacement level."""

    position: Position
    predicted: float
    actual: float | None
    """Nothing where the draft took every candidate the pool held at the
    position, leaving it priced against nobody."""

    error: float | None
    """Points the board's replacement level sat below the real one, and nothing
    for the same reason `actual` is."""

    wrongly_expected_drafted: int
    """Candidates the board removed from the pool that the room left in it."""

    wrongly_expected_undrafted: int
    """Candidates the board priced replacement from that the room took."""


def calibrate_baselines(
    board: ValueBoard, picks: Sequence[DraftedPick]
) -> tuple[BaselineError, ...]:
    """Price each position's replacement again from the players the room left.

    The board assumes the draft runs in ESPN's rank order and takes the first
    `teams * rounds` players, then prices replacement from the remainder. The
    actual undrafted set settles both halves of that at once.
    """
    if not picks:
        raise ValueError("an empty record prices replacement against the whole pool")
    candidates = [line.candidate for line in board.entries]
    predicted = board.predicted_drafted
    drafted = {pick.player_id for pick in picks}
    actual = replacement_levels(candidates, drafted)

    errors: list[BaselineError] = []
    for position, baseline in board.baselines.items():
        pool = [c for c in candidates if c.position is position]
        level = actual[position]
        errors.append(
            BaselineError(
                position=position,
                predicted=baseline,
                actual=level,
                error=None if level is None else level - baseline,
                wrongly_expected_drafted=sum(
                    1
                    for c in pool
                    if c.player_id in predicted and c.player_id not in drafted
                ),
                wrongly_expected_undrafted=sum(
                    1
                    for c in pool
                    if c.player_id not in predicted and c.player_id in drafted
                ),
            )
        )
    return tuple(errors)


@dataclass(frozen=True, slots=True)
class Deviation:
    """One pick that was not the top of the board when it was made."""

    overall_pick_number: int
    taken: BoardEntry | None
    """Nothing where the player was never on the board, which is an absence of
    value rather than a low one."""

    best_available: BoardEntry
    value_forgone: float | None
    """Nothing for the same reason `taken` is."""


def build_deviation_log(
    board: ValueBoard, picks: Sequence[DraftedPick], *, team_id: int
) -> tuple[Deviation, ...]:
    """Every pick of one team's that the board would not have made.

    Availability is read from the whole room, since what the board would have
    taken depends on every pick before this one rather than on this team's.

    Every pick counts, however it reached the board. ESPN consumes the staged
    list and its own rankings under one token, so which of the two produced a
    pick is not recoverable, and a team that stages a board and lets the clock
    run has drafted from it either way.
    """
    if not any(pick.team_id == team_id for pick in picks):
        raise ValueError(f"team {team_id} took none of these picks")
    entries = {line.candidate.player_id: line for line in board.entries}
    taken: set[int] = set()
    deviations: list[Deviation] = []
    for pick in sorted(picks, key=lambda pick: pick.overall_pick_number):
        if pick.team_id == team_id:
            best = next(
                (
                    line
                    for line in board.entries
                    if line.candidate.player_id not in taken
                ),
                None,
            )
            if best is not None and best.candidate.player_id != pick.player_id:
                entry = entries.get(pick.player_id)
                deviations.append(
                    Deviation(
                        overall_pick_number=pick.overall_pick_number,
                        taken=entry,
                        best_available=best,
                        value_forgone=None
                        if entry is None
                        else best.value - entry.value,
                    )
                )
        taken.add(pick.player_id)
    return tuple(deviations)


@dataclass(frozen=True, slots=True)
class RosterPlayer:
    """One drafted player, in both of the currencies a roster is scored in."""

    player_id: int
    eligible_slots: frozenset[int]
    """ESPN's own slot ids. The solve matches them against the league's slots
    and interprets neither."""

    adjusted_points: float
    """Availability-adjusted expected points: what the board was built from."""

    raw_points: float
    """ESPN's projection as published."""


@dataclass(frozen=True, slots=True)
class Lineup:
    starters: tuple[int, ...]
    """The players the slots take, best first."""

    starting_points: float
    bench_points: float
    """What everyone else contributes, discounted to the share of the season
    the slot in front of them is expected to be vacant."""

    points: float
    """What the roster is worth: `starting_points` and `bench_points` together."""


@dataclass(frozen=True, slots=True)
class Standing:
    team_id: int
    lineup: Lineup
    gap_to_leader: float
    """Points behind the strongest roster."""


@dataclass(frozen=True, slots=True)
class PlaceDisagreement:
    team_id: int
    adjusted_place: int
    raw_place: int


@dataclass(frozen=True)
class RosterRanking:
    adjusted: tuple[Standing, ...]
    raw: tuple[Standing, ...]
    disagreements: tuple[PlaceDisagreement, ...]


def _solve_lineup(
    players: Sequence[RosterPlayer],
    starting_slots: Mapping[int, int],
    points: Callable[[RosterPlayer], float],
) -> Lineup:
    """Fill the starting slots with the best assignment the roster allows.

    Exhaustive rather than greedy: filling each slot with the best player it
    can hold spends a flex on someone a narrower slot needed, and the total it
    reports looks the same either way.
    """
    scored = sorted(
        ((points(player), player) for player in players),
        key=lambda pair: (-pair[0], pair[1].player_id),
    )
    graph = build_slot_graph(
        {player.player_id: player.eligible_slots for player in players},
        starting_slots=starting_slots,
    )
    slots = tuple(graph.seats)

    @cache
    def fill(index: int, remaining: tuple[int, ...]) -> tuple[float, tuple[int, ...]]:
        if index == len(scored):
            return 0.0, ()
        score, player = scored[index]
        eligible = graph.slots_by_player[player.player_id]
        best, chosen = fill(index + 1, remaining)
        for seat, slot in enumerate(slots):
            if remaining[seat] and slot in eligible:
                after = (*remaining[:seat], remaining[seat] - 1, *remaining[seat + 1 :])
                below, taken = fill(index + 1, after)
                if score + below > best:
                    best, chosen = score + below, (player.player_id, *taken)
        return best, chosen

    starting_points, starters = fill(0, tuple(graph.seats.values()))
    started = set(starters)
    bench_points = VACANT_SLOT_SHARE * sum(
        score for score, player in scored if player.player_id not in started
    )
    return Lineup(
        starters=starters,
        starting_points=starting_points,
        bench_points=bench_points,
        points=starting_points + bench_points,
    )


def _standings(
    rosters: Mapping[int, Sequence[RosterPlayer]],
    starting_slots: Mapping[int, int],
    points: Callable[[RosterPlayer], float],
) -> tuple[Standing, ...]:
    lineups = {
        team_id: _solve_lineup(players, starting_slots, points)
        for team_id, players in rosters.items()
    }
    ordered = sorted(lineups.items(), key=lambda team: (-team[1].points, team[0]))
    leader = ordered[0][1].points
    return tuple(
        Standing(team_id=team_id, lineup=lineup, gap_to_leader=leader - lineup.points)
        for team_id, lineup in ordered
    )


def rank_rosters(
    rosters: Mapping[int, Sequence[RosterPlayer]],
    *,
    starting_slots: Mapping[int, int],
) -> RosterRanking:
    """Rank every team by its best starting lineup, in both currencies.

    Only starters score and a third elite runner fills no third slot, so a
    roster is worth its lineup rather than its players. Replacement level
    cancels between whole teams and stays out.

    Both rankings come back, because the adjusted one shares its inputs with
    the decisions it is ranking and the unadjusted one does not. Where the two
    disagree, the disagreement is the result.
    """
    if not rosters:
        raise ValueError("no rosters to rank against one another")
    # ESPN sends every slot the game defines and zeroes the ones the league
    # does not field, so a zero here is ordinary and only the total is a claim
    # about the lineup.
    if sum(starting_slots.values()) < 1:
        raise ValueError(
            "a lineup with no starting slot ranks every roster on its bench"
        )
    adjusted = _standings(
        rosters, starting_slots, lambda player: player.adjusted_points
    )
    raw = _standings(rosters, starting_slots, lambda player: player.raw_points)
    places = {standing.team_id: place for place, standing in enumerate(raw, start=1)}
    return RosterRanking(
        adjusted=adjusted,
        raw=raw,
        disagreements=tuple(
            PlaceDisagreement(
                team_id=standing.team_id,
                adjusted_place=place,
                raw_place=places[standing.team_id],
            )
            for place, standing in enumerate(adjusted, start=1)
            if places[standing.team_id] != place
        ),
    )
