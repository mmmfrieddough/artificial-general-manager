"""The league's activity feed, and what each of its events means.

ESPN carries activity and chat on one communication surface, one topic per
event, and says what an event is only through a numeric message type. The tables
below name the transaction and settings events out of a set running to well over
a hundred, so an id outside them keeps its number and gets no name.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

TRANSACTION_TOPIC = "ACTIVITY_TRANSACTIONS"
"""The topic type carrying adds, drops and trade events."""

SETTINGS_TOPIC = "ACTIVITY_SETTINGS"
"""The topic type carrying a change to the league's settings.

These two are the ones asked for. The surface also holds `ACTIVITY_STATUS`,
`CHAT_ALL_MEMBERS` and `CHAT_DIRECT_MESSAGE`, whose messages put other things in
the same keys."""

EVENT_NAMES: Mapping[int, str] = {
    103: "ACQUISITION_SETTINGS_TYPE_CHANGE",
    105: "DIVISION_ADD",
    106: "DIVISION_MODIFY",
    107: "DIVISION_REMOVE",
    111: "DRAFT_SETTINGS_DATE_CHANGE",
    163: "TEAM_DIVISION_CHANGE",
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
    219: "ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_ENABLED",
    220: "ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_DISABLED",
    224: "TRANSACTION_TRADE_ACCEPT_TRADE",
    # A second id for a trade offer. Matching on 184 alone misses the event.
    230: "TRANSACTION_TRADE_PROPOSAL_TRADE",
    236: "TRANSACTION_TRADE_VETO_TRADE",
}

UNLISTED_EVENT_NAMES: Mapping[int, str] = {
    # A trade executing once its review ends, one message per player it moves.
    244: "TRADE_EXECUTED",
}
"""Ids the live feed emits that ESPN's own table above leaves unnamed, under
names of our own."""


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

    previous_value: str | None
    value: str | None
    """A setting's old and new value, in that setting's own encoding, where the
    two team fields would otherwise carry them: a count, an id, an epoch
    instant, or an abbreviation. Nothing outside a settings topic."""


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


def _message(payload: Mapping[str, Any], *, setting: bool) -> ActivityMessage:
    event_type_id = payload["messageTypeId"]
    teams: tuple[Any, Any] = (payload.get("from"), payload.get("to"))
    values: tuple[str | None, str | None] = (None, None)
    if setting:
        values = (_value(teams[0]), _value(teams[1]))
        teams = (None, None)
    return ActivityMessage(
        message_id=payload["id"],
        event_type_id=event_type_id,
        event=EVENT_NAMES.get(event_type_id) or UNLISTED_EVENT_NAMES.get(event_type_id),
        occurred_at=_instant(payload.get("date")),
        author=payload.get("author"),
        target_id=payload.get("targetId"),
        from_team_id=teams[0],
        to_team_id=teams[1],
        previous_value=values[0],
        value=values[1],
    )


def _value(raw: Any) -> str | None:
    return None if raw is None else str(raw)


def _topic(payload: Mapping[str, Any]) -> ActivityTopic:
    return ActivityTopic(
        topic_id=payload["id"],
        topic_type=payload["type"],
        occurred_at=_instant(payload.get("date")),
        messages=tuple(
            _message(message, setting=payload["type"] == SETTINGS_TOPIC)
            for message in payload.get("messages") or ()
        ),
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
            "filterType": {"value": [TRANSACTION_TOPIC, SETTINGS_TOPIC]},
            "limit": limit,
            "offset": offset,
            # ESPN rejects a limit with no sort, and the sort decides which
            # topics the limit keeps rather than only their order.
            "sortMessageDate": {"sortPriority": 1, "sortAsc": False},
        }
    }
