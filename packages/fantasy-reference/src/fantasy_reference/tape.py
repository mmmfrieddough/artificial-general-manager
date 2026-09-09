"""What changed hands in the league lately, and what was left out of it.

The tape is bounded by rules stated here rather than by a judgement taken per
turn. A transaction reaches it because a player moved between two teams or
between a team and free agency inside the window; everything else is counted
under the rule that dropped it, and those counts go to the service log so an
empty tape can be told from a broken rule.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from espn_fantasy import MoveStage, Transaction, TransactionItem, move_stage

DRAFT = "DRAFT"
"""The stage a completed draft pick is filed under."""

WINDOW = timedelta(days=14)
"""How far back the tape reaches. Two scoring periods covers the waiver run
that has just processed and the one before it, which is as far back as a claim,
a drop, or a rival's trade still bears on what to do this week."""

CAP = 40
"""The most moves the tape carries, newest kept. A busy waiver week in a full
league fills this, and the block says how many it left behind."""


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
    """Only the items that changed hands. A record mixing a move with a slot
    change would otherwise render the slot change as a move to the same team."""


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


def _took_effect(record: Transaction) -> datetime:
    """When the move happened, rather than when it was asked for. A claim filed
    on Sunday and run on Wednesday is a Wednesday event, and dating it to the
    filing would age it out of the window while its effect was a day old."""
    return record.processed_at or record.proposed_at


def _moves(record: Transaction) -> tuple[TransactionItem, ...]:
    return tuple(item for item in record.items if item.from_team_id != item.to_team_id)


def _dropped(record: Transaction, *, since: datetime) -> Omission | None:
    """Which rule drops a record, or nothing where none of them does.

    `move_stage` is what separates a move from a record that only describes
    one: a decline and a veto each repeat the refused offer's own items while
    carrying an executed status, so a status test alone puts a trade that never
    happened on the tape as a completed one.
    """
    if _took_effect(record) < since:
        return Omission.OUTSIDE_WINDOW
    if record.stage == DRAFT:
        return Omission.DRAFT
    stage = move_stage(record)
    if stage is None or not _moves(record):
        return Omission.NO_MOVE
    # Filing a claim and the run granting it are two changes, and only the
    # second one moved a player.
    if stage is not MoveStage.EXECUTED:
        return Omission.UNEXECUTED
    return None


def material(history: Sequence[Transaction], *, now: datetime) -> Tape:
    """Apply the rules to one league's transaction history."""
    since = now - WINDOW
    omitted: dict[Omission, int] = {}
    kept: list[Transaction] = []
    for record in history:
        reason = _dropped(record, since=since)
        if reason is None:
            kept.append(record)
        else:
            omitted[reason] = omitted.get(reason, 0) + 1
    # Position in ESPN's array is not a stated order, and the cap keeps the
    # newest, so the sort decides which moves survive it rather than only how
    # they read. One nightly run stamps every claim it granted alike, which is
    # where the identifier stops that array order deciding it after all.
    kept.sort(key=lambda record: (_took_effect(record), record.transaction_id))
    if len(kept) > CAP:
        omitted[Omission.OVER_CAP] = len(kept) - CAP
        kept = kept[-CAP:]
    return Tape(
        events=tuple(
            Event(
                at=_took_effect(record),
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
