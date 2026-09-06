"""Which lineups a roster can legally be set to from where it stands, and
whether one proposed change is among them.

A lineup change is legal when every player it moves lands in a slot ESPN
lists him as eligible for, no slot holds more players than the league seats
there, and nobody who has locked is moved. Each of those is a fact the caller
supplies, and a slot id is matched against the league's and never read as
anything else.
"""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, auto
from functools import cache
from itertools import islice

from .eligibility import SlotGraph, build_slot_graph
from .locks import (
    BindingDeadline,
    LockState,
    PlayerGame,
    PlayerLock,
    binding_deadline,
    player_locks,
)


@dataclass(frozen=True, slots=True)
class LineupPlayer:
    """One player as a lineup change finds him."""

    player_id: int
    eligible_slots: frozenset[int]
    """ESPN's own slot ids, matched against the league's and never
    interpreted."""

    slot: int
    """The slot he holds now. He is started where it is one the league seats
    somebody in, and not started otherwise. Whatever ESPN lists, it is a slot
    he may keep: staying moves nobody, and the platform refuses nothing."""

    game: PlayerGame | None
    """The game his lock is read from, or nothing where nothing locks him in
    the period, a bye being the ordinary reason."""


@dataclass(frozen=True, slots=True)
class Placement:
    slot: int
    player_id: int


@dataclass(frozen=True, slots=True)
class LegalLineup:
    placements: tuple[Placement, ...]
    """Every started player and his slot, locked starters included, by slot
    and then by player."""

    vacant: tuple[int, ...]
    """One slot id per seat left empty."""


@dataclass(frozen=True)
class LegalLineups:
    total: int
    """How many lineups fill as many seats as the roster can, however many
    are listed."""

    lineups: tuple[LegalLineup, ...]
    """The first of them up to the limit asked for, in an order that means
    nothing."""

    locked: tuple[int, ...]
    """Players every lineup leaves where he is: started in his slot, or not
    started at all."""


class LineupFault(StrEnum):
    """One way a proposed lineup is not legal."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    NOT_ROSTERED = auto()
    PLACED_TWICE = auto()
    NOT_A_STARTING_SLOT = auto()
    """The slot seats nobody: the bench, injured reserve, one the league does
    not field, or an id it has no slot for."""

    OVER_SEATS = auto()
    INELIGIBLE = auto()
    """Moved into a slot ESPN does not list him for."""

    LOCKED = auto()
    """Moved after locking, out of his slot or into one."""


@dataclass(frozen=True, slots=True)
class LineupProblem:
    fault: LineupFault
    player_id: int | None
    """Nothing where the fault is a slot's rather than a player's."""

    slot: int | None
    """The slot the placement named. For a locked player it is the starting
    slot the proposal puts him in, and nothing where it leaves him out of
    the started slots."""


@dataclass(frozen=True, slots=True)
class Move:
    player_id: int
    from_slot: int | None
    """The started slot he leaves, and nothing where he was not started."""

    to_slot: int | None
    """The started slot he lands in, and nothing where the change takes him
    out of the started slots."""


@dataclass(frozen=True)
class LineupValidation:
    legal: bool
    problems: tuple[LineupProblem, ...]
    moves: tuple[Move, ...]
    """What the change does to the current lineup, by player."""

    deadline: BindingDeadline
    """What the moves have to be made by: the earliest lock among the players
    moved, with the ones already locked named. While any moved player's
    kickoff is unpublished the instant is an upper bound and he is named
    beside it."""

    vacant: tuple[int, ...]
    """One slot id per seat the proposal leaves empty. The platform accepts an
    empty seat, so this is a fact about the lineup rather than a fault."""


def _roster(
    players: Sequence[LineupPlayer],
    starting_slots: Mapping[int, int],
    now: datetime,
) -> tuple[dict[int, LineupPlayer], SlotGraph, dict[int, PlayerLock]]:
    if not players:
        raise ValueError("a roster with nobody on it")
    roster: dict[int, LineupPlayer] = {}
    for player in players:
        if player.player_id in roster:
            raise ValueError(f"player {player.player_id} is on the roster twice")
        roster[player.player_id] = player
    graph = build_slot_graph(
        {
            player_id: player.eligible_slots | {player.slot}
            for player_id, player in roster.items()
        },
        starting_slots=starting_slots,
    )
    locks = player_locks(
        {player_id: player.game for player_id, player in roster.items()}, now=now
    )
    return roster, graph, locks


def _vacant(seats: Mapping[int, int], filled: Mapping[int, int]) -> tuple[int, ...]:
    return tuple(
        slot for slot, count in seats.items() for _ in range(count - filled[slot])
    )


def enumerate_legal_lineups(
    players: Sequence[LineupPlayer],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
    limit: int,
) -> LegalLineups:
    """The lineups the roster can be set to from where it stands.

    A locked player stays where he is and, where he is started, keeps his
    seat. Each lineup fills as many seats as the roster can, and `total`
    counts those. A lineup leaving a fillable seat empty is legal too, since
    the platform accepts it, and is neither counted nor listed.

    `now` is compared against the kickoffs directly, so all of them are aware
    or all are naive.
    """
    if limit < 1:
        raise ValueError("a page of fewer than one lineup lists nothing")
    roster, graph, locks = _roster(players, starting_slots, now)
    slots = tuple(graph.seats)
    unfilled = dict(graph.seats)
    fixed: list[Placement] = []
    locked: list[int] = []
    movable: list[int] = []
    # Players eligible for the same slots share the memo's states, so like
    # players are kept together.
    for player_id in sorted(roster, key=lambda p: (graph.slots_by_player[p], p)):
        if locks[player_id].state is not LockState.LOCKED:
            movable.append(player_id)
            continue
        locked.append(player_id)
        slot = roster[player_id].slot
        if slot in unfilled:
            if not unfilled[slot]:
                raise ValueError(f"more locked players hold slot {slot} than it seats")
            unfilled[slot] -= 1
            fixed.append(Placement(slot=slot, player_id=player_id))
    eligible = tuple(graph.slots_by_player[player_id] for player_id in movable)

    def seatings(
        index: int, remaining: tuple[int, ...]
    ) -> Iterator[tuple[int, tuple[int, ...]]]:
        """Each open seat the player at `index` may take, with the seats left
        after he takes it."""
        for seat, slot in enumerate(slots):
            if remaining[seat] and slot in eligible[index]:
                yield (
                    slot,
                    (*remaining[:seat], remaining[seat] - 1, *remaining[seat + 1 :]),
                )

    @cache
    def filled(index: int, remaining: tuple[int, ...]) -> tuple[int, int]:
        """The most seats the players from `index` on can fill, and how many
        lineups fill that many."""
        if index == len(movable):
            return 0, 1
        best, ways = filled(index + 1, remaining)
        for _, after in seatings(index, remaining):
            count, branches = filled(index + 1, after)
            count += 1
            if count > best:
                best, ways = count, branches
            elif count == best:
                ways += branches
        return best, ways

    def lineups(
        index: int, remaining: tuple[int, ...]
    ) -> Iterator[tuple[Placement, ...]]:
        if index == len(movable):
            yield tuple(fixed)
            return
        best, _ = filled(index, remaining)
        for slot, after in seatings(index, remaining):
            if filled(index + 1, after)[0] + 1 == best:
                placement = Placement(slot=slot, player_id=movable[index])
                for rest in lineups(index + 1, after):
                    yield (placement, *rest)
        if filled(index + 1, remaining)[0] == best:
            yield from lineups(index + 1, remaining)

    open_seats = tuple(unfilled.values())
    _, total = filled(0, open_seats)
    found = LegalLineups(
        total=total,
        lineups=tuple(
            LegalLineup(
                placements=tuple(sorted(chosen, key=lambda p: (p.slot, p.player_id))),
                vacant=_vacant(graph.seats, Counter(p.slot for p in chosen)),
            )
            for chosen in islice(lineups(0, open_seats), limit)
        ),
        locked=tuple(sorted(locked)),
    )
    # The memo sits in a cycle with the closure that owns it, so nothing frees
    # it on return but the collector.
    filled.cache_clear()
    return found


def validate_lineup_change(
    players: Sequence[LineupPlayer],
    placements: Sequence[Placement],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> LineupValidation:
    """Whether the roster can be set to `placements` from where it stands.

    `placements` is the whole proposed lineup: every started player and his
    slot. A rostered player it leaves out is not started. The moves are what
    it changes, and their deadline is the earliest lock among the players
    moved rather than among the whole roster.
    """
    roster, graph, locks = _roster(players, starting_slots, now)

    def started(slot: int | None) -> int | None:
        return slot if slot in graph.seats else None

    problems: list[LineupProblem] = []
    proposed: dict[int, int] = {}
    held = Counter[int]()
    for placement in placements:
        player_id, slot = placement.player_id, placement.slot
        if player_id not in roster:
            problems.append(LineupProblem(LineupFault.NOT_ROSTERED, player_id, slot))
            continue
        if player_id in proposed:
            problems.append(LineupProblem(LineupFault.PLACED_TWICE, player_id, slot))
            continue
        proposed[player_id] = slot
        if slot not in graph.seats:
            problems.append(
                LineupProblem(LineupFault.NOT_A_STARTING_SLOT, player_id, slot)
            )
            continue
        held[slot] += 1
        if slot not in graph.slots_by_player[player_id]:
            problems.append(LineupProblem(LineupFault.INELIGIBLE, player_id, slot))
    for slot, count in held.items():
        if count > graph.seats[slot]:
            problems.append(LineupProblem(LineupFault.OVER_SEATS, None, slot))
    moves: list[Move] = []
    for player_id, player in sorted(roster.items()):
        before, after = started(player.slot), started(proposed.get(player_id))
        if before != after:
            moves.append(Move(player_id=player_id, from_slot=before, to_slot=after))
    problems.extend(
        LineupProblem(LineupFault.LOCKED, move.player_id, move.to_slot)
        for move in moves
        if locks[move.player_id].state is LockState.LOCKED
    )
    return LineupValidation(
        legal=not problems,
        problems=tuple(problems),
        moves=tuple(moves),
        deadline=binding_deadline(locks[move.player_id] for move in moves),
        vacant=_vacant(graph.seats, held),
    )
