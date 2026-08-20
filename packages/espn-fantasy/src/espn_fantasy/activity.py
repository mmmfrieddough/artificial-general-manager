"""The league's activity feed, and what each of its events means.

ESPN carries activity and chat on one communication surface, one topic per
event, and says what an event is only through a numeric message type. The names
below are ESPN's own for the ids a transaction reader meets; the wider table
runs to well over a hundred, so an id outside this one keeps its number and
gets no name rather than a guessed one.

The feed is not scoped to the reading session the way transactions are, but it
is not a way around that scoping either: an executed add appears here for
everyone, and a pending waiver claim produces no event at all.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

TRANSACTION_TOPIC = "ACTIVITY_TRANSACTIONS"
"""The topic type carrying adds, drops and trade events. The surface also holds
`ACTIVITY_STATUS`, `ACTIVITY_SETTINGS`, `CHAT_ALL_MEMBERS` and
`CHAT_DIRECT_MESSAGE`."""

EVENT_NAMES: Mapping[int, str] = {
    119: "DRAFT_STATUS_DRAFT_COMPLETE",
    176: "TRADE_SETTINGS_REVISION_HOURS_CHANGE",
    177: "TRADE_SETTINGS_VOTES_REQ_CHANGE",
    178: "TRANSACTION_FREEAGENT_ADD",
    179: "TRANSACTION_FREEAGENT_DROP",
    180: "TRANSACTION_WAIVER_ADD",
    181: "TRANSACTION_WAIVER_DROP",
    182: "TRANSACTION_TRADE_ACCEPT",
    183: "TRANSACTION_TRADE_DECLINE",
    184: "TRANSACTION_TRADE_PROPOSAL",
    185: "TRANSACTION_TRADE_UPHOLD",
    186: "TRANSACTION_TRADE_VETO",
    187: "TRANSACTION_TRADE_PROCESSED",
    188: "TRANSACTION_ROSTER",
    189: "TRANSACTION_DRAFT",
    # A second id for a trade offer, and the one a proposal was seen to emit.
    # Matching on 184 alone misses the event.
    230: "TRANSACTION_TRADE_PROPOSAL_TRADE",
}


@dataclass(frozen=True, slots=True)
class ActivityMessage:
    message_id: str
    event_type_id: int
    """ESPN's numeric message type, kept because the names above cover only
    part of its range."""

    event: str | None
    """ESPN's own name for that type, and nothing for an id outside the table."""

    occurred_at: datetime | None
    author: str | None
    """The acting member's SWID, empty on events ESPN generated itself."""

    target_id: int | None
    """What the event is about: the player added, dropped or traded."""

    from_team_id: int | None
    to_team_id: int | None
    """The teams an event moved a player between, on transaction events. Chat
    topics carry the same two keys for something else."""


@dataclass(frozen=True, slots=True)
class ActivityTopic:
    topic_id: str
    topic_type: str
    """ESPN's own token, one of the five the surface carries."""

    occurred_at: datetime | None
    messages: tuple[ActivityMessage, ...]
    """One event usually writes one message, except a trade offer, which writes
    one per player it moves."""


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def _message(payload: Mapping[str, Any]) -> ActivityMessage:
    event_type_id = payload["messageTypeId"]
    return ActivityMessage(
        message_id=payload["id"],
        event_type_id=event_type_id,
        event=EVENT_NAMES.get(event_type_id),
        occurred_at=_instant(payload.get("date")),
        author=payload.get("author"),
        target_id=payload.get("targetId"),
        from_team_id=payload.get("from"),
        to_team_id=payload.get("to"),
    )


def _topic(payload: Mapping[str, Any]) -> ActivityTopic:
    return ActivityTopic(
        topic_id=payload["id"],
        topic_type=payload["type"],
        occurred_at=_instant(payload.get("date")),
        messages=tuple(_message(message) for message in payload.get("messages") or ()),
    )


def parse_activity(payload: Any) -> tuple[ActivityTopic, ...]:
    """Build the feed, in the order ESPN returned it.

    The sort is asked for in the request because it decides which topics a
    bounded read gets back at all, which reordering the page afterwards cannot
    recover.
    """
    topics = (payload or {}).get("topics")
    if topics is None:
        raise ValueError("no topics")
    return tuple(_topic(topic) for topic in topics)


def activity_filter(
    *, topic_types: Sequence[str], limit: int, offset: int
) -> dict[str, Any]:
    """The `X-Fantasy-Filter` body selecting which slice of the feed to return."""
    return {
        "topics": {
            "filterType": {"value": list(topic_types)},
            "limit": limit,
            "offset": offset,
            "sortMessageDate": {"sortPriority": 1, "sortAsc": False},
        }
    }
