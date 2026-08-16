"""Canonical lineup-lock records.

ESPN Fantasy is the operational source for locks, and the deterministic engine's
game-time rules anticipate one from a scheduled kickoff. This module holds
neither — only the record either of them produces.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from fantasy_state._time import require_aware_datetimes


class LockPolicy(Enum):
    """Which of ESPN's two roster lock-time settings the league applies."""

    INDIVIDUAL_AT_SCHEDULED_KICKOFF = "individual_at_scheduled_kickoff"
    FIRST_GAME_OF_WEEK = "first_game_of_week"


class LockState(Enum):
    """Whether a player may still be moved between the lineup and the bench.

    `UNKNOWN` is required rather than a guess wherever the binding kickoff is
    not established. ESPN publishes nothing about whether a game whose
    scheduled kickoff passes while the game is delayed locks at the scheduled
    or the actual time, nor about a game moved to another day after lineups
    were set.
    """

    UNLOCKED = "unlocked"
    LOCKED = "locked"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class PlayerLock:
    """One player's lock for one scoring period, as of a moment.

    A lock state is a fact about a clock, so `as_of` bounds it: a record read at
    the top of a write sequence has expired by the third write without changing.
    `locks_at` is kept because the deadline binding a decision is the earliest
    kickoff among the players it touches — a minimum over kickoffs rather than
    over states — and is absent, with `binding_game_id`, when no kickoff was
    established.

    `policy` is league-wide, carried per player because it makes
    `binding_game_id` legible: under `FIRST_GAME_OF_WEEK` the binding game is
    one the player is not in.
    """

    player_id: str
    season: int
    scoring_period: int
    state: LockState
    policy: LockPolicy
    as_of: datetime
    locks_at: datetime | None = None
    binding_game_id: str | None = None

    def __post_init__(self) -> None:
        require_aware_datetimes(self)
