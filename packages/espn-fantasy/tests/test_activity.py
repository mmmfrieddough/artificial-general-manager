"""What the activity feed asks ESPN for, and what its numbers mean."""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import read_activity_since, read_recent_activity
from espn_fantasy.activity import parse_activity

pytestmark = pytest.mark.anyio

HAPPENED_AT = 1_755_000_000_000
FREEAGENT_ADD = 178
TRADE_OFFER_EVENT = 230
UNKNOWN_EVENT = 266


def message_body(message_type_id: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": f"message-{message_type_id}",
        "messageTypeId": message_type_id,
        "date": HAPPENED_AT,
        "author": SWID,
    } | extra


def topic_body(topic_id: str, *, messages: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": topic_id,
        "type": "ACTIVITY_TRANSACTIONS",
        "date": HAPPENED_AT,
        "messages": messages,
    }


def test_a_trade_offer_is_decoded_from_the_id_the_league_actually_emits() -> None:
    (topic,) = parse_activity(
        {
            "topics": [
                topic_body(
                    "offered",
                    messages=[
                        message_body(TRADE_OFFER_EVENT, targetId=4429795, to=4),
                        message_body(TRADE_OFFER_EVENT, targetId=3139477, to=1),
                    ],
                )
            ]
        }
    )

    assert [message.event for message in topic.messages] == [
        "TRANSACTION_TRADE_PROPOSAL_TRADE",
        "TRANSACTION_TRADE_PROPOSAL_TRADE",
    ]
    assert [message.target_id for message in topic.messages] == [4429795, 3139477]
    assert [message.to_team_id for message in topic.messages] == [4, 1]


def test_an_event_outside_the_table_keeps_its_number_and_gets_no_name() -> None:
    (topic,) = parse_activity(
        {
            "topics": [
                topic_body(
                    "mixed",
                    messages=[
                        message_body(FREEAGENT_ADD, targetId=4429795, to=4),
                        message_body(UNKNOWN_EVENT),
                    ],
                )
            ]
        }
    )

    added, unnamed = topic.messages
    assert added.event == "TRANSACTION_FREEAGENT_ADD"
    assert unnamed.event is None
    assert unnamed.event_type_id == UNKNOWN_EVENT
    assert unnamed.target_id is None


async def test_the_feed_is_asked_for_with_the_sort_its_limit_requires() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"topics": []})

    http = build_client(handler, clock=FakeClock())
    try:
        await read_recent_activity(
            http, season=2026, league_id=9998887, limit=10, offset=25
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/leagues/9998887/communication/")
    topics = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
    assert topics["filterType"]["value"] == [
        "ACTIVITY_TRANSACTIONS",
        "ACTIVITY_SETTINGS",
    ]
    assert topics["limit"] == 10
    assert topics["offset"] == 25
    assert topics["sortMessageDate"] == {"sortPriority": 1, "sortAsc": False}


def test_a_drop_alone_names_its_team_where_every_other_drop_does() -> None:
    """A drop with no add puts its team under `for` and a lineup slot and -1
    where the teams go. Read like any other drop, it is a drop by nobody."""
    (topic,) = parse_activity(
        {
            "topics": [
                topic_body(
                    "dropped",
                    messages=[
                        message_body(
                            239, targetId=3915416, **{"for": 4, "from": 20, "to": -1}
                        )
                    ],
                )
            ]
        }
    )

    (dropped,) = topic.messages
    assert dropped.event == "TRANSACTION_ROSTER_DROP"
    assert (dropped.from_team_id, dropped.to_team_id) == (None, 4)


async def test_the_feed_is_paged_back_until_a_page_reaches_past_the_instant() -> None:
    """Stopping at the first page loses a busy week's oldest events, and paging
    on past the instant reads the whole season on every turn."""
    day = 86_400_000
    topics = [
        topic_body(f"topic-{index}", messages=[]) | {"date": HAPPENED_AT - index * day}
        for index in range(60)
    ]
    offsets: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
        offsets.append(page["offset"])
        start = page["offset"]
        return httpx.Response(
            200, json={"topics": topics[start : start + page["limit"]]}
        )

    http = build_client(handler, clock=FakeClock())
    try:
        read = await read_activity_since(
            http,
            season=2026,
            league_id=9998887,
            since=datetime.fromtimestamp((HAPPENED_AT - 30 * day) / 1000, UTC),
        )
    finally:
        await http.aclose()

    assert offsets == [0, 25]
    assert len(read) == 50
