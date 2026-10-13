"""The league's activity feed, and what each of its events means.

ESPN carries activity and chat on one communication surface, one topic per
event, and says what an event is only through a numeric message type. The table
below names the transaction events out of a set running to well over a hundred,
so an id outside it keeps its number and gets no name.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

TRANSACTION_TOPIC = "ACTIVITY_TRANSACTIONS"
"""The topic type carrying adds, drops and trade events, and the only one asked
for. The surface also holds `ACTIVITY_STATUS`, `ACTIVITY_SETTINGS`,
`CHAT_ALL_MEMBERS` and `CHAT_DIRECT_MESSAGE`, whose messages put other things
in the same keys."""

EVENT_NAMES: Mapping[int, str] = {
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
    # A second id for a trade offer. Matching on 184 alone misses the event.
    230: "TRANSACTION_TRADE_PROPOSAL_TRADE",
}

UNLISTED_EVENT_NAMES: Mapping[int, str] = {
    # A trade executing once its review ends, one message per player it moves.
    244: "TRADE_EXECUTED",
}
"""Ids the live feed emits that the client's own table has no name for, named
here for what they were observed to carry."""


@dataclass(frozen=True, slots=True)
class ActivityMessage:
    message_id: str
    event_type_id: int
    event: str | None
    """ESPN's own name for that type, ours for an id only the live feed
    emits, and nothing for any other."""

    occurred_at: datetime | None
    author: str | None
    """The acting member's SWID, empty on events ESPN generated itself."""

    target_id: int | None
    """What the event is about: the player added, dropped or traded."""

    from_team_id: int | None
    to_team_id: int | None


@dataclass(frozen=True, slots=True)
class ActivityTopic:
    topic_id: str
    topic_type: str
    """ESPN's own token for what the topic carries."""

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
        event=EVENT_NAMES.get(event_type_id) or UNLISTED_EVENT_NAMES.get(event_type_id),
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
    """Build the feed, in the order ESPN returned it."""
    topics = (payload or {}).get("topics")
    if topics is None:
        raise ValueError("no topics")
    return tuple(_topic(topic) for topic in topics)


def activity_filter(*, limit: int, offset: int) -> dict[str, Any]:
    """The `X-Fantasy-Filter` body selecting which slice of the feed to return."""
    return {
        "topics": {
            "filterType": {"value": [TRANSACTION_TOPIC]},
            "limit": limit,
            "offset": offset,
            # ESPN rejects a limit with no sort, and the sort decides which
            # topics the limit keeps rather than only their order.
            "sortMessageDate": {"sortPriority": 1, "sortAsc": False},
        }
    }
