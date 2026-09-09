"""What changed hands in the league lately, and what was left out of it.

A transaction reaches the tape because a player moved between two teams or
between a team and free agency inside the window. Everything else is counted
under the rule that dropped it.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from espn_fantasy import (
    DRAFT_PICK,
    MoveStage,
    Transaction,
    TransactionItem,
    happened_at,
    move_stage,
)

WINDOW = timedelta(days=14)
"""How far back the tape reaches. Two scoring periods covers the waiver run
that has just processed and the one before it, which is as far back as a claim,
a drop, or a rival's trade still bears on what to do this week."""

CAP = 40
"""The most moves the tape carries, newest kept. A busy waiver week in a full
league fills this."""


class Omission(Enum):
    """Why a record the history carried is not on the tape."""

    OUTSIDE_WINDOW = "older than the window"
    DRAFT = "draft picks"
    NO_MOVE = "records that carry no move"
    UNEXECUTED = "moves that have not happened"
    OVER_CAP = "beyond the cap"


@dataclass(frozen=True, slots=True)
class Event:
    """One executed move, at the moment it took effect."""

    at: datetime
    team_id: int
    filed_by_league_processor: bool
    bid_amount: int
    items: tuple[TransactionItem, ...]
    """Only the items that changed hands."""


@dataclass(frozen=True, slots=True)
class Tape:
    """The league's recent moves, oldest first, and what the rules dropped."""

    events: tuple[Event, ...]
    since: datetime
    read: int
    """How many history records the rules were applied to."""

    omitted: Mapping[Omission, int]

    @property
    def players(self) -> tuple[int, ...]:
        """Every player named here, so one figures read carries them all."""
        return tuple(
            sorted({item.player_id for event in self.events for item in event.items})
        )


def _moves(record: Transaction) -> tuple[TransactionItem, ...]:
    return tuple(item for item in record.items if item.from_team_id != item.to_team_id)


def _dropped(record: Transaction, *, since: datetime) -> Omission | None:
    """Which rule drops a record, or nothing where none of them does."""
    if happened_at(record) < since:
        return Omission.OUTSIDE_WINDOW
    if record.stage == DRAFT_PICK:
        return Omission.DRAFT
    stage = move_stage(record)
    if stage is None or not _moves(record):
        return Omission.NO_MOVE
    if stage is not MoveStage.EXECUTED:
        return Omission.UNEXECUTED
    return None


def material(history: Sequence[Transaction], *, now: datetime) -> Tape:
    """Apply the rules to one league's transaction history."""
    since = now - WINDOW
    omitted: Counter[Omission] = Counter()
    kept: list[Transaction] = []
    for record in history:
        reason = _dropped(record, since=since)
        if reason is None:
            kept.append(record)
        else:
            omitted[reason] += 1
    # The cap keeps the newest, so this sort decides which moves survive it.
    # One nightly run stamps every claim it granted alike, and the id breaks
    # that tie rather than ESPN's array position, which is not a stated order.
    kept.sort(key=lambda record: (happened_at(record), record.transaction_id))
    if len(kept) > CAP:
        omitted[Omission.OVER_CAP] = len(kept) - CAP
        kept = kept[-CAP:]
    return Tape(
        events=tuple(
            Event(
                at=happened_at(record),
                team_id=record.team_id,
                filed_by_league_processor=record.filed_by_league_processor,
                bid_amount=record.bid_amount,
                items=_moves(record),
            )
            for record in kept
        ),
        since=since,
        read=len(history),
        omitted=omitted,
    )
