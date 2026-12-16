"""What a complete add/drop pair leaves the roster holding, and whether it is
legal from where the roster stands.

A roster carries a fixed number of places, so taking a player on means giving
one up, and what the pair is worth is the difference between the best lineup
before it and the best lineup after.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, StrEnum, auto

from .locks import (
    BindingDeadline,
    LockState,
    PlayerGame,
    binding_deadline,
    player_locks,
)
from .optimizer import LineupCandidate, OptimalLineup, optimize_current_lineup
from .position import Position, positions_over


class Holding(Enum):
    """Where a player a transaction names is now."""

    ROSTERED = auto()
    INJURED_RESERVE = auto()
    """Held, and not in one of the roster's own places, so dropping him opens
    none."""

    AVAILABLE = auto()
    """Nobody holds him. Whether adding him is a claim or an immediate add is
    a question about the league's acquisition rules rather than about this."""

    HELD_ELSEWHERE = auto()


@dataclass(frozen=True, slots=True)
class TransactionPlayer:
    """One player a transaction names, as the transaction finds him."""

    player_id: int
    holding: Holding
    game: PlayerGame | None
    """The game his lock is read from, or nothing where nothing locks him in
    the period. A roster move locks separately from a lineup change, so the
    flag carried here is the platform's roster one."""

    position: Position | None = None
    """His primary position, which a position limit counts him at. Nothing
    where the engine does not decode it, and such a player counts toward no
    limit."""


@dataclass(frozen=True, slots=True)
class RosterChange:
    """One complete transaction: what it takes on and what it gives up."""

    name: str
    add: frozenset[int] = frozenset()
    drop: frozenset[int] = frozenset()


class TransactionFault(StrEnum):
    """One way a transaction cannot be made from where the roster stands."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    NOT_ROSTERED = auto()
    """Dropped, and this roster does not hold him."""

    ALREADY_ROSTERED = auto()
    UNAVAILABLE = auto()
    """Added, and another team holds him. A trade rather than an add."""

    ADDED_AND_DROPPED = auto()
    LOCKED = auto()
    """His roster move has closed, so he can be neither added nor dropped."""

    OVER_ROSTER_LIMIT = auto()
    """More players added than the roster has places for once the drops are
    counted."""

    OVER_POSITION_LIMIT = auto()
    """More players of a position than the league allows once the transaction
    lands. ESPN judges the whole roster a move leaves, so a roster already over
    at one position is refused a move at any other."""


@dataclass(frozen=True, slots=True)
class TransactionProblem:
    fault: TransactionFault
    player_id: int | None
    """Nothing where the fault is the roster's rather than a player's."""

    position: Position | None = None
    """The position over its limit, and nothing under any other fault."""


@dataclass(frozen=True, slots=True)
class TransactionCheck:
    legal: bool
    problems: tuple[TransactionProblem, ...]
    open_spots: int
    """Roster places holding nobody as the roster stands, injured reserve out
    of both the places and the players in them."""

    open_spots_after: int
    """The same count once the transaction lands. Negative where it does not
    fit, and its size is then the drops the pair is still missing."""

    deadline: BindingDeadline
    """Read over the players added and dropped rather than the whole roster."""


@dataclass(frozen=True, slots=True)
class ChangeOutcome:
    """One transaction, and the roster it would leave behind."""

    name: str
    check: TransactionCheck
    lineup: OptimalLineup | None
    """The best lineup the resulting roster could be set to, and nothing where
    the transaction is not legal to begin with."""

    gain: float | None
    """What the transaction is worth against taking no action, and nothing
    where the transaction is not legal to begin with."""


@dataclass(frozen=True, slots=True)
class RosterChangeComparison:
    current: OptimalLineup
    """Taking no action, which is the alternative every transaction is priced
    against."""

    changes: tuple[ChangeOutcome, ...]
    """In the order they were asked. Ranking them is a judgement about purpose
    as much as about points, so nothing here is ordered by the gain."""


def validate_transaction(
    named: Sequence[TransactionPlayer],
    change: RosterChange,
    *,
    rostered: int,
    capacity: int,
    by_position: Mapping[Position, int],
    limits: Mapping[Position, int],
    now: datetime,
) -> TransactionCheck:
    """Whether this transaction can be made from where the roster stands.

    `named` carries the facts for every player the change adds or drops, and a
    change naming one it does not carry is refused rather than answered.
    `rostered` is how many players the roster holds now and `capacity` how many
    places it has, both with injured reserve out. `by_position` is the same
    roster counted by position and `limits` the most of each position the league
    allows, a position it leaves out having no limit.

    A change that adds and drops nobody is refused rather than answered
    legal: taking no action is the alternative every transaction is priced
    against rather than a transaction of its own.

    `now` is compared against the kickoffs directly, so all of them are aware
    or all are naive.
    """
    if not change.add and not change.drop:
        raise ValueError(f"change '{change.name}' adds and drops nobody")
    facts = {player.player_id: player for player in named}
    if len(facts) != len(named):
        raise ValueError("a player named twice among the transaction's facts")
    moved = change.add | change.drop
    if not moved <= facts.keys():
        raise ValueError(
            f"no facts for players the change names: {sorted(moved - facts.keys())}"
        )
    held = {Holding.ROSTERED, Holding.INJURED_RESERVE}
    problems = [
        TransactionProblem(TransactionFault.ADDED_AND_DROPPED, player_id)
        for player_id in sorted(change.add & change.drop)
    ]
    for player_id in sorted(change.add - change.drop):
        holding = facts[player_id].holding
        if holding in held:
            problems.append(
                TransactionProblem(TransactionFault.ALREADY_ROSTERED, player_id)
            )
        elif holding is Holding.HELD_ELSEWHERE:
            problems.append(TransactionProblem(TransactionFault.UNAVAILABLE, player_id))
    problems.extend(
        TransactionProblem(TransactionFault.NOT_ROSTERED, player_id)
        for player_id in sorted(change.drop - change.add)
        if facts[player_id].holding not in held
    )
    locks = player_locks(
        {player_id: facts[player_id].game for player_id in moved}, now=now
    )
    problems.extend(
        TransactionProblem(TransactionFault.LOCKED, player_id)
        for player_id in sorted(locks)
        if locks[player_id].state is LockState.LOCKED
    )
    # An injured reserve drop frees no place: he is held without occupying one.
    arriving = [
        facts[player_id]
        for player_id in change.add - change.drop
        if facts[player_id].holding not in held
    ]
    leaving = [
        facts[player_id]
        for player_id in change.drop - change.add
        if facts[player_id].holding is Holding.ROSTERED
    ]
    open_spots = capacity - rostered
    open_spots_after = open_spots + len(leaving) - len(arriving)
    if open_spots_after < 0:
        problems.append(TransactionProblem(TransactionFault.OVER_ROSTER_LIMIT, None))
    after = Counter(by_position)
    after.update(player.position for player in arriving if player.position)
    after.subtract(player.position for player in leaving if player.position)
    problems.extend(
        TransactionProblem(
            TransactionFault.OVER_POSITION_LIMIT, None, position=excess.position
        )
        for excess in positions_over(after, limits)
    )
    return TransactionCheck(
        legal=not problems,
        problems=tuple(problems),
        open_spots=open_spots,
        open_spots_after=open_spots_after,
        deadline=binding_deadline(locks.values()),
    )


def simulate_roster_change(
    players: Sequence[LineupCandidate],
    additions: Sequence[LineupCandidate],
    changes: Sequence[RosterChange],
    *,
    named: Sequence[TransactionPlayer],
    starting_slots: Mapping[int, int],
    capacity: int,
    by_position: Mapping[Position, int],
    limits: Mapping[Position, int],
    now: datetime,
) -> RosterChangeComparison:
    """Price each complete transaction against taking no action.

    `players` is the roster as it stands, injured reserve out, `additions` the
    players a change may take on, and `named` the transaction-side facts for
    everyone the changes add or drop. A change is answered on the roster it
    would leave behind: the best lineup that roster can be set to, and what
    that lineup is projected for against the best one available now.

    The two lineups are compared on `total_points`, their whole projected
    totals, rather than on the seat-level figures beside it, which cover what a
    decision can still reach and so cover different seats on each roster.

    A transaction that is not legal carries its problems and no lineup: there
    is no roster to answer about. A change naming a player `named` does not
    carry, or adding one `additions` does not, is refused.
    """
    if not changes:
        raise ValueError("no changes to compare against the roster as it stands")
    pool = {player.player_id: player for player in additions}
    # Every change is checked before any of them is priced, so a malformed one
    # is refused without the roster search behind the rest being spent.
    checks = []
    for change in changes:
        check = validate_transaction(
            named,
            change,
            rostered=len(players),
            capacity=capacity,
            by_position=by_position,
            limits=limits,
            now=now,
        )
        if check.legal and not change.add <= pool.keys():
            raise ValueError(
                f"change '{change.name}' adds players it supplies no figures "
                f"for: {sorted(change.add - pool.keys())}"
            )
        checks.append(check)

    current = optimize_current_lineup(players, starting_slots=starting_slots, now=now)
    outcomes: list[ChangeOutcome] = []
    for change, check in zip(changes, checks, strict=True):
        if not check.legal:
            outcomes.append(
                ChangeOutcome(name=change.name, check=check, lineup=None, gain=None)
            )
            continue
        after = [
            player for player in players if player.player_id not in change.drop
        ] + [pool[player_id] for player_id in sorted(change.add)]
        lineup = optimize_current_lineup(after, starting_slots=starting_slots, now=now)
        outcomes.append(
            ChangeOutcome(
                name=change.name,
                check=check,
                lineup=lineup,
                gain=lineup.total_points - current.total_points,
            )
        )
    return RosterChangeComparison(current=current, changes=tuple(outcomes))
