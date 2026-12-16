"""Whether a roster can be set to a proposed lineup from where it stands.

A lineup change is legal when every player it moves lands in a slot ESPN
lists him as eligible for, no slot holds more players than the league seats
there, nobody who has locked is moved, and the roster holds no position over
the league's limit. Each of those is a fact the caller supplies, and a slot id
is matched against the league's and never read as anything else.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, auto

from .eligibility import SlotGraph, build_slot_graph
from .locks import (
    BindingDeadline,
    LockState,
    PlayerGame,
    binding_deadline,
    player_locks,
)
from .position import Position


@dataclass(frozen=True, slots=True)
class LineupPlayer:
    """One player as a lineup change finds him."""

    player_id: int
    eligible_slots: frozenset[int]
    """ESPN's own slot ids for him."""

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

    OVER_POSITION_LIMIT = auto()
    """The roster holds more players of a position than the league allows, and
    ESPN refuses it every lineup change until a roster move clears that."""


@dataclass(frozen=True, slots=True)
class LineupProblem:
    fault: LineupFault
    player_id: int | None
    """Nothing where the fault is a slot's rather than a player's."""

    slot: int | None
    """The slot the placement named. For a locked player it is the starting
    slot the proposal puts him in, and nothing where it leaves him out of
    the started slots."""

    position: Position | None = None
    """The position over its limit, and nothing under any other fault."""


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
    """Read over the players moved rather than the whole roster."""

    vacant: tuple[int, ...]
    """One slot id per seat the proposal leaves empty. The platform accepts an
    empty seat, so this is a fact about the lineup rather than a fault."""


def placeable_slots(
    players: Iterable[LineupPlayer], *, starting_slots: Mapping[int, int]
) -> SlotGraph:
    """Where a lineup change may put each of these players: ESPN's eligibility
    for him, and the slot he already holds."""
    return build_slot_graph(
        {player.player_id: player.eligible_slots | {player.slot} for player in players},
        starting_slots=starting_slots,
    )


def validate_lineup_change(
    players: Sequence[LineupPlayer],
    placements: Sequence[Placement],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
    over_limit: Sequence[Position] = (),
) -> LineupValidation:
    """Whether the roster can be set to `placements` from where it stands.

    `players` is everyone a lineup change may place, and `placements` the whole
    proposed lineup: every started player and his slot. A rostered player it
    leaves out is not started. The moves are what it changes, and their
    deadline is the earliest lock among the players moved rather than among
    the whole roster. `over_limit` is each position the roster holds over the
    league's limit, which faults any change that moves somebody.

    `now` is compared against the kickoffs directly, so all of them are aware
    or all are naive.
    """
    if not players:
        raise ValueError("a roster with nobody on it")
    roster: dict[int, LineupPlayer] = {}
    for player in players:
        if player.player_id in roster:
            raise ValueError(f"player {player.player_id} is on the roster twice")
        roster[player.player_id] = player
    graph = placeable_slots(roster.values(), starting_slots=starting_slots)
    locks = player_locks(
        {player_id: player.game for player_id, player in roster.items()}, now=now
    )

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
    if moves:
        problems.extend(
            LineupProblem(
                LineupFault.OVER_POSITION_LIMIT, None, None, position=position
            )
            for position in over_limit
        )
    return LineupValidation(
        legal=not problems,
        problems=tuple(problems),
        moves=tuple(moves),
        deadline=binding_deadline(locks[move.player_id] for move in moves),
        vacant=tuple(
            slot
            for slot, count in graph.seats.items()
            for _ in range(count - held[slot])
        ),
    )
