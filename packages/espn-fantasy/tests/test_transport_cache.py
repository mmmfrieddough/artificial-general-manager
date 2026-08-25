"""What a shared cache changes about a read, all of which fails silently: a
stale answer, a duplicate refresh, and two requests sharing one entry read the
same as a working cache from outside.
"""

import httpx
import pytest
from conftest import FakeCache, FakeClock, build_client
from espn_fantasy.transport import CacheKey, EspnStatusError, RequestTelemetry
from espn_fantasy.transport.client import _cache_key

pytestmark = pytest.mark.anyio

LEAGUE_URL = (
    "https://lm-api-reads.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/9998887"
)
LEAGUE = "league"


class RefreshingClock(FakeClock):
    """A clock whose next wait is where another caller's answer lands."""

    def __init__(self) -> None:
        super().__init__()
        self._pending: tuple[FakeCache, CacheKey, str] | None = None

    def lands(self, cache: FakeCache, key: CacheKey, document: str) -> None:
        self._pending = (cache, key, document)

    async def sleep(self, seconds: float) -> None:
        await super().sleep(seconds)
        if self._pending is not None:
            cache, key, document = self._pending
            self._pending = None
            cache.store(key, document=document, etag=None)


def json_ok(payload: object, etag: str | None = None) -> httpx.Response:
    return httpx.Response(
        200, json=payload, headers={} if etag is None else {"ETag": etag}
    )


async def test_a_read_within_its_max_age_is_answered_without_asking_espn() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok({"id": 1})

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    client = build_client(handler, clock=clock, cache=cache)

    first = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    clock.now += 30.0
    second = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    await client.aclose()

    assert first.payload == second.payload == {"id": 1}
    assert (first.age, second.age) == (0.0, 30.0)
    assert len(seen) == 1


async def test_a_read_past_its_max_age_revalidates_and_reuses_the_document() -> None:
    seen: list[httpx.Request] = []
    records: list[RequestTelemetry] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.headers.get("if-none-match") == 'W/"abc"':
            return httpx.Response(304)
        return json_ok({"id": 1}, etag='W/"abc"')

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    client = build_client(handler, clock=clock, cache=cache, telemetry=records.append)

    await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    clock.now += 120.0
    revalidated = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    # The confirmation renews the document, so this one is served locally again.
    clock.now += 30.0
    renewed = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    await client.aclose()

    assert revalidated.payload == renewed.payload == {"id": 1}
    # The reuse is as old as the confirmation, not as old as the document.
    assert (revalidated.age, renewed.age) == (0.0, 30.0)
    assert len(seen) == 2
    assert [record.outcome for record in records] == ["ok", "not_modified", "cached"]


async def test_a_changed_document_replaces_the_one_stored_under_its_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok({"id": 2}, etag='W/"second"')

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    cache.store(
        _cache_key(LEAGUE, LEAGUE_URL, None, None),
        document='{"id": 1}',
        etag='W/"first"',
    )
    client = build_client(handler, clock=clock, cache=cache)

    clock.now += 120.0
    answer = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    clock.now += 120.0
    await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    await client.aclose()

    assert answer.payload == {"id": 2}
    assert seen[0].headers["if-none-match"] == 'W/"first"'
    assert seen[1].headers["if-none-match"] == 'W/"second"'


async def test_two_views_of_one_league_do_not_answer_for_each_other() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_ok({"view": request.url.params["view"]})

    clock = FakeClock()
    client = build_client(handler, clock=clock, cache=FakeCache(clock.monotonic))

    settings = await client.get_json(
        operation=LEAGUE, url=LEAGUE_URL, params={"view": "mSettings"}, max_age=60.0
    )
    teams = await client.get_json(
        operation=LEAGUE, url=LEAGUE_URL, params={"view": "mTeam"}, max_age=60.0
    )
    await client.aclose()

    assert settings.payload == {"view": "mSettings"}
    assert teams.payload == {"view": "mTeam"}


async def test_a_caller_waits_for_the_refresh_another_one_is_making() -> None:
    seen: list[httpx.Request] = []
    records: list[RequestTelemetry] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok({"id": 3})

    clock = RefreshingClock()
    cache = FakeCache(clock.monotonic)
    key = _cache_key(LEAGUE, LEAGUE_URL, None, None)
    cache.store(key, document='{"id": 1}', etag=None)

    clock.now += 120.0
    cache.claim_refresh(key)
    clock.lands(cache, key, '{"id": 2}')
    client = build_client(handler, clock=clock, cache=cache, telemetry=records.append)
    answer = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    await client.aclose()

    assert answer.payload == {"id": 2}
    assert seen == []
    assert [record.outcome for record in records] == ["coalesced"]


async def test_a_caller_accepting_nothing_stale_asks_rather_than_waiting() -> None:
    """Accepting nothing older than the moment of asking is what a read before
    a write does, and neither a stored document nor someone else's refresh in
    progress answers it."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok({"id": 3})

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    key = _cache_key(LEAGUE, LEAGUE_URL, None, None)
    cache.store(key, document='{"id": 1}', etag=None)

    clock.now += 1.0
    cache.claim_refresh(key)
    client = build_client(handler, clock=clock, cache=cache)
    answer = await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=0.0)
    await client.aclose()

    assert answer.payload == {"id": 3}
    assert len(seen) == 1
    assert clock.slept == []


async def test_a_refused_read_leaves_the_key_free_for_the_next_caller() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    client = build_client(handler, clock=clock, cache=cache)

    with pytest.raises(EspnStatusError):
        await client.get_json(operation=LEAGUE, url=LEAGUE_URL, max_age=60.0)
    await client.aclose()

    assert cache.leases == {}
