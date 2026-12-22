"""What the activity feed asks ESPN for, and what its numbers mean."""

import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from conftest import SWID, FakeCache, FakeClock, build_client
from espn_fantasy import HeldFeed, read_activity_since, read_recent_activity
from espn_fantasy.activity import parse_activity, recorded_activity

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


class _Held:
    """A store that keeps what it is given, as the installation's does."""

    def __init__(self) -> None:
        self.topics: dict[str, Mapping[str, Any]] = {}
        self.covered_from: datetime | None = None

    def held(self, *, season: int, league_id: int) -> HeldFeed:
        return HeldFeed(topics=dict(self.topics), covered_from=self.covered_from)

    def hold(
        self,
        *,
        season: int,
        league_id: int,
        topics: Iterable[Mapping[str, Any]],
        covered_from: datetime,
    ) -> None:
        self.topics |= {topic["id"]: topic for topic in topics}
        self.covered_from = covered_from


DAY = 86_400_000


def _days_back(days: int) -> datetime:
    return datetime.fromtimestamp((HAPPENED_AT - days * DAY) / 1000, UTC)


async def _read(
    feed: list[dict[str, Any]], store: _Held, *, since: datetime
) -> tuple[list[int], tuple[str, ...]]:
    """The offsets asked for, and the topics read, newest first."""
    offsets: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
        offsets.append(page["offset"])
        start = page["offset"]
        return httpx.Response(200, json={"topics": feed[start : start + page["limit"]]})

    http = build_client(handler, clock=FakeClock())
    try:
        read = await read_activity_since(
            http, season=2026, league_id=9998887, since=since, store=store
        )
    finally:
        await http.aclose()
    return offsets, tuple(topic.topic_id for topic in read)


async def test_a_held_feed_is_asked_only_for_what_was_posted_since() -> None:
    """Reading the whole window on every turn costs a request per page."""
    older = [
        topic_body(f"topic-{index}", messages=[]) | {"date": HAPPENED_AT - index * DAY}
        for index in range(60)
    ]
    store = _Held()
    first, _ = await _read(older, store, since=_days_back(30))
    assert first == [0, 25]

    newer = [
        topic_body(f"new-{index}", messages=[]) | {"date": HAPPENED_AT + 1 + index}
        for index in (2, 1, 0)
    ]
    offsets, read = await _read([*newer, *older], store, since=_days_back(30))

    assert offsets == [0]
    assert read[:4] == ("new-2", "new-1", "new-0", "topic-0")
    assert read[-1] == "topic-30"


async def test_a_window_reaching_past_what_is_held_is_read_back_to_its_start() -> None:
    feed = [
        topic_body(f"topic-{index}", messages=[]) | {"date": HAPPENED_AT - index * DAY}
        for index in range(60)
    ]
    store = _Held()
    await _read(feed, store, since=_days_back(10))

    offsets, read = await _read(feed, store, since=_days_back(55))

    assert offsets == [0, 25, 50]
    assert len(read) == 56


async def test_a_later_page_is_never_older_than_the_page_before_it() -> None:
    older = [
        topic_body(f"topic-{index}", messages=[]) | {"date": HAPPENED_AT - index * DAY}
        for index in range(60)
    ]
    feed = older
    clock = FakeClock()
    cache = FakeCache(clock.monotonic)

    def handler(request: httpx.Request) -> httpx.Response:
        page = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
        start = page["offset"]
        return httpx.Response(200, json={"topics": feed[start : start + page["limit"]]})

    http = build_client(handler, clock=clock, cache=cache)
    try:
        await read_recent_activity(http, season=2026, league_id=9998887)
        clock.now = 20.0
        await read_recent_activity(http, season=2026, league_id=9998887, offset=25)
        clock.now = 70.0
        feed = [
            topic_body("new", messages=[]) | {"date": HAPPENED_AT + 1},
            *older,
        ]
        read = await read_activity_since(
            http,
            season=2026,
            league_id=9998887,
            since=_days_back(40),
            max_age=60.0,
            store=_Held(),
        )
    finally:
        await http.aclose()

    assert [topic.topic_id for topic in read] == [
        "new",
        *(f"topic-{index}" for index in range(41)),
    ]


def test_a_kept_topic_that_cannot_be_read_costs_only_itself() -> None:
    good = {"id": "good", "type": "ACTIVITY_SETTINGS", "messages": []}
    bad = {"id": "bad", "type": "ACTIVITY_SETTINGS", "messages": [{"id": "m"}]}

    assert [topic.topic_id for topic in recorded_activity([bad, good])] == ["good"]
