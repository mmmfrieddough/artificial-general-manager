"""When each player stops being movable, and which of those instants binds a
decision.

A player locks at his own game's scheduled kickoff, so a roster stays partly
editable all week and a decision has as many deadlines as it touches players.
Each lock instant is supplied by the caller, so a league that locks every
player at the week's first game passes that one kickoff for all of them.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto


class LockState(Enum):
    LOCKED = auto()
    OPEN = auto()

    UNSCHEDULED = auto()
    """Movable now, and the hour that ends is unpublished: a game carrying no
    start time yet, or a week the schedule has not reached. The late weeks of a
    season carry both."""

    NO_GAME = auto()
    """The player's team does not play in the period, so nothing locks him. A
    bye is the ordinary reason."""


@dataclass(frozen=True, slots=True)
class PlayerGame:
    """The game one player's lock is taken from, in the period under decision."""

    kickoff: datetime | None
    """The scheduled kickoff, and nothing where the game carries no start time
    the platform will lock against. A lock runs off the scheduled time rather
    than the one the game actually starts at, so a delay does not move it."""

    reported_locked: bool = False
    """The platform's own lock flag for the action being taken. Lineups, roster
    moves and trades lock separately, so the caller passes the flag its own
    decision needs."""


@dataclass(frozen=True, slots=True)
class PlayerLock:
    player_id: int
    state: LockState
    locks_at: datetime | None
    """The kickoff the state was read against, where the game has one."""


@dataclass(frozen=True, slots=True)
class BindingDeadline:
    """What a decision has to be finished by, and what that answer omits."""

    at: datetime | None
    """The earliest lock still ahead among the players the decision touches,
    and nothing where none of them has a published one left."""

    players: tuple[int, ...]
    """Who locks then. An afternoon kickoff takes several at once."""

    locked: tuple[int, ...]
    """Touched players already locked. The decision cannot move these at all,
    so it is impossible as it stands rather than merely late."""

    unscheduled: tuple[int, ...]
    """Touched players whose lock is coming at an unpublished hour. While any
    of these is outstanding `at` is an upper bound rather than the answer: a
    kickoff published later can land before it and never after."""


def player_locks(
    games: Mapping[int, PlayerGame | None], *, now: datetime
) -> dict[int, PlayerLock]:
    """Read each player's lock off his own game.

    `games` gives the game a player's lock comes from, or `None` where nothing
    locks him in the period, a bye being the ordinary reason. A game whose
    start time is unpublished is not that case: it belongs here carrying no
    kickoff, the lock being real and its hour unknown.

    Either signal locks him, so the read errs toward locked. `now` is compared
    against the kickoffs directly, so all of them are aware or all are naive.
    """
    return {
        player_id: _lock(player_id, game, now=now) for player_id, game in games.items()
    }


def _lock(player_id: int, game: PlayerGame | None, *, now: datetime) -> PlayerLock:
    return PlayerLock(
        player_id=player_id,
        state=_state(game, now=now),
        locks_at=game.kickoff if game is not None else None,
    )


def _state(game: PlayerGame | None, *, now: datetime) -> LockState:
    if game is None:
        return LockState.NO_GAME
    if game.reported_locked or (game.kickoff is not None and game.kickoff <= now):
        return LockState.LOCKED
    if game.kickoff is None:
        return LockState.UNSCHEDULED
    return LockState.OPEN


def binding_deadline(locks: Iterable[PlayerLock]) -> BindingDeadline:
    """The earliest lock among the players a decision touches.

    Promoting the later of two players after the earlier has kicked off leaves
    the slot the earlier vacated empty, so the whole decision is bound by the
    earliest.
    """
    locks = tuple(locks)
    ahead = sorted(
        (lock.locks_at, lock.player_id)
        for lock in locks
        if lock.state is LockState.OPEN and lock.locks_at is not None
    )
    at = ahead[0][0] if ahead else None
    return BindingDeadline(
        at=at,
        players=tuple(player_id for kickoff, player_id in ahead if kickoff == at),
        locked=tuple(
            lock.player_id for lock in locks if lock.state is LockState.LOCKED
        ),
        unscheduled=tuple(
            lock.player_id for lock in locks if lock.state is LockState.UNSCHEDULED
        ),
    )
