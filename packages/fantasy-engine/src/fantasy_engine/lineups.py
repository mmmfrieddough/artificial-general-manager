"""Which lineups a roster can legally be set to from where it stands, and
whether one proposed change is among them.

A lineup is legal when every started player sits in a slot ESPN lists him as
eligible for, no slot holds more players than the league seats there, and
nobody who has locked is moved. Each of those is a fact the caller supplies,
and a slot id is matched against the league's and never read as anything else.
"""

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
class RosteredPlayer:
    """One player as a lineup change finds him."""

    player_id: int
    eligible_slots: frozenset[int]
    """ESPN's own slot ids, matched against the league's and never
    interpreted."""

    slot: int
    """The slot he holds now. He is started where it is one the league seats
    somebody in, and not started otherwise."""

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
    """How many legal lineups the roster admits, however many are listed."""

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
    LOCKED = auto()
    """Moved after locking, out of his slot or into one."""


@dataclass(frozen=True, slots=True)
class LineupProblem:
    fault: LineupFault
    player_id: int | None
    """Nothing where the fault is a slot's rather than a player's."""

    slot: int | None
    """The slot the placement named, and nothing where a locked starter was
    left out of the lineup."""


@dataclass(frozen=True, slots=True)
class Move:
    player_id: int
    from_slot: int
    to_slot: int | None
    """Nothing where the change takes him out of the started slots."""


@dataclass(frozen=True)
class LineupValidation:
    legal: bool
    problems: tuple[LineupProblem, ...]
    moves: tuple[Move, ...]
    """What the change does to the current lineup, by player."""

    deadline: BindingDeadline
    """What the moves have to be made by: the earliest lock among the players
    moved, with the ones already locked named."""

    vacant: tuple[int, ...]
    """One slot id per seat the proposal leaves empty. The platform accepts an
    empty seat, so this is a fact about the lineup rather than a fault."""


def _by_id(players: Sequence[RosteredPlayer]) -> dict[int, RosteredPlayer]:
    roster: dict[int, RosteredPlayer] = {}
    for player in players:
        if player.player_id in roster:
            raise ValueError(f"player {player.player_id} is on the roster twice")
        roster[player.player_id] = player
    return roster


def _graph(
    roster: Mapping[int, RosteredPlayer], starting_slots: Mapping[int, int]
) -> SlotGraph:
    return build_slot_graph(
        {player_id: player.eligible_slots for player_id, player in roster.items()},
        starting_slots=starting_slots,
    )


def _locks(
    roster: Mapping[int, RosteredPlayer], now: datetime
) -> dict[int, PlayerLock]:
    return player_locks(
        {player_id: player.game for player_id, player in roster.items()}, now=now
    )


def _vacant(
    seats: Mapping[int, int], placements: Sequence[Placement]
) -> tuple[int, ...]:
    filled = {slot: 0 for slot in seats}
    for placement in placements:
        filled[placement.slot] += 1
    return tuple(
        slot for slot, count in seats.items() for _ in range(count - filled[slot])
    )


def _ordered(placements: Sequence[Placement]) -> tuple[Placement, ...]:
    return tuple(sorted(placements, key=lambda p: (p.slot, p.player_id)))


def enumerate_legal_lineups(
    players: Sequence[RosteredPlayer],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
    limit: int,
) -> LegalLineups:
    """Every lineup the roster can be set to from where it stands.

    A locked player stays where he is and, where he is started, keeps his
    seat. Each lineup fills as many seats as the roster can. One that leaves a
    fillable seat empty is legal too, since the platform accepts it, and is
    not listed because the lineup here with that seat vacated is it.

    `now` is compared against the kickoffs directly, so all of them are aware
    or all are naive.
    """
    roster = _by_id(players)
    graph = _graph(roster, starting_slots)
    locks = _locks(roster, now)
    slots = tuple(graph.seats)
    remaining = list(graph.seats.values())
    fixed: list[Placement] = []
    movable: list[RosteredPlayer] = []
    for player_id, player in sorted(roster.items()):
        if locks[player_id].state is not LockState.LOCKED:
            movable.append(player)
        elif player.slot in graph.seats:
            seat = slots.index(player.slot)
            if not remaining[seat]:
                raise ValueError(
                    f"more locked players hold slot {player.slot} than it seats"
                )
            remaining[seat] -= 1
            fixed.append(Placement(slot=player.slot, player_id=player_id))
    eligible = tuple(graph.slots_by_player[player.player_id] for player in movable)

    @cache
    def filled(index: int, remaining: tuple[int, ...]) -> tuple[int, int]:
        """The most seats the players from `index` on can fill, and how many
        lineups fill that many."""
        if index == len(movable):
            return 0, 1
        best, ways = filled(index + 1, remaining)
        for seat, slot in enumerate(slots):
            if remaining[seat] and slot in eligible[index]:
                after = (*remaining[:seat], remaining[seat] - 1, *remaining[seat + 1 :])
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
            yield ()
            return
        best, _ = filled(index, remaining)
        player_id = movable[index].player_id
        for seat, slot in enumerate(slots):
            if remaining[seat] and slot in eligible[index]:
                after = (*remaining[:seat], remaining[seat] - 1, *remaining[seat + 1 :])
                if filled(index + 1, after)[0] + 1 == best:
                    for rest in lineups(index + 1, after):
                        yield (Placement(slot=slot, player_id=player_id), *rest)
        if filled(index + 1, remaining)[0] == best:
            yield from lineups(index + 1, remaining)

    open_seats = tuple(remaining)
    _, total = filled(0, open_seats)
    return LegalLineups(
        total=total,
        lineups=tuple(
            LegalLineup(
                placements=_ordered((*fixed, *chosen)),
                vacant=_vacant(graph.seats, (*fixed, *chosen)),
            )
            for chosen in islice(lineups(0, open_seats), limit)
        ),
        locked=tuple(
            player_id
            for player_id in sorted(roster)
            if locks[player_id].state is LockState.LOCKED
        ),
    )


def validate_lineup_change(
    players: Sequence[RosteredPlayer],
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
    roster = _by_id(players)
    graph = _graph(roster, starting_slots)
    locks = _locks(roster, now)
    problems: list[LineupProblem] = []
    seen: set[int] = set()
    proposed: dict[int, int] = {}
    held: dict[int, list[Placement]] = {slot: [] for slot in graph.seats}
    for placement in placements:
        player_id, slot = placement.player_id, placement.slot
        if player_id not in roster:
            problems.append(LineupProblem(LineupFault.NOT_ROSTERED, player_id, slot))
        elif player_id in seen:
            problems.append(LineupProblem(LineupFault.PLACED_TWICE, player_id, slot))
        elif slot not in graph.seats:
            seen.add(player_id)
            problems.append(
                LineupProblem(LineupFault.NOT_A_STARTING_SLOT, player_id, slot)
            )
        else:
            seen.add(player_id)
            proposed[player_id] = slot
            held[slot].append(placement)
            if slot not in graph.slots_by_player[player_id]:
                problems.append(LineupProblem(LineupFault.INELIGIBLE, player_id, slot))
    for slot, seated in held.items():
        if len(seated) > graph.seats[slot]:
            problems.append(LineupProblem(LineupFault.OVER_SEATS, None, slot))
    moves = tuple(
        Move(
            player_id=player_id, from_slot=player.slot, to_slot=proposed.get(player_id)
        )
        for player_id, player in sorted(roster.items())
        if proposed.get(player_id)
        != (player.slot if player.slot in graph.seats else None)
    )
    deadline = binding_deadline(locks[move.player_id] for move in moves)
    problems.extend(
        LineupProblem(LineupFault.LOCKED, player_id, proposed.get(player_id))
        for player_id in deadline.locked
    )
    return LineupValidation(
        legal=not problems,
        problems=tuple(problems),
        moves=moves,
        deadline=deadline,
        vacant=_vacant(graph.seats, [p for seated in held.values() for p in seated]),
    )
