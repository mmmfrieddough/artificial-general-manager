"""The record going missing without the read that fed it going missing too."""

from pathlib import Path

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import CachedRead, CacheKey, EspnHttpClient
from fantasy_state import LoggingReadCache, open_observations

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


KEY = CacheKey(dataset="players", request="https://example.invalid/players?week=3")
SOURCE = "espn-fantasy"


class FailingObservations:
    def record(self, **_: object) -> bool:
        raise OSError("no space left on device")


class Cache:
    def __init__(self) -> None:
        self.stored: dict[CacheKey, str] = {}

    def load(self, key: CacheKey) -> CachedRead | None:
        return None

    def store(self, key: CacheKey, *, document: str, etag: str | None) -> None:
        self.stored[key] = document

    def renew(self, key: CacheKey) -> None: ...

    def invalidate(self, dataset: str) -> None: ...

    def claim_refresh(self, key: CacheKey) -> str | None:
        return "holder"

    def release_refresh(self, key: CacheKey, holder: str) -> None: ...


def test_a_document_the_cache_takes_is_recorded_without_being_asked(
    tmp_path: Path,
) -> None:
    observations = open_observations(tmp_path / "observations.sqlite3")
    cache = LoggingReadCache(Cache(), observations, source=SOURCE)

    cache.store(KEY, document='{"players": []}', etag=None)

    kept = observations.history(source=SOURCE, dataset=KEY.dataset, request=KEY.request)
    assert [entry.document for entry in kept] == ['{"players": []}']


def test_a_record_that_cannot_be_written_does_not_cost_the_read() -> None:
    # Every source read passes through here, so a full disk under the record
    # would take out every ESPN read in the installation with it.
    inner = Cache()
    cache = LoggingReadCache(inner, FailingObservations(), source=SOURCE)  # type: ignore[arg-type]

    cache.store(KEY, document='{"players": []}', etag=None)

    assert inner.stored[KEY] == '{"players": []}'


@pytest.mark.parametrize("dataset", ["players", "teams"])
def test_the_request_recorded_is_the_one_a_reader_can_understand(
    tmp_path: Path, dataset: str
) -> None:
    # A digest would be enough to key a cache and useless to anyone asking
    # months later which week a stored figure belonged to.
    observations = open_observations(tmp_path / "observations.sqlite3")
    key = CacheKey(dataset=dataset, request=f"https://example.invalid/{dataset}?week=3")
    LoggingReadCache(Cache(), observations, source=SOURCE).store(
        key, document="{}", etag=None
    )

    assert observations.history(source=SOURCE, dataset=dataset, request=key.request)


async def test_an_ordinary_read_feeds_the_record_without_the_reader_knowing(
    tmp_path: Path,
) -> None:
    # The whole point of composing this under the cache: a consumer asks a
    # source a question for its own reasons and the record fills anyway.
    observations = open_observations(tmp_path / "observations.sqlite3")
    http = EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="S2"),
        cache=LoggingReadCache(Cache(), observations, source=SOURCE),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"teams": []})
        ),
        telemetry=lambda record: None,
    )
    try:
        answer = await http.get_json(
            operation="teams",
            url="https://example.invalid/league",
            params={"view": "mTeam"},
        )
    finally:
        await http.aclose()

    assert answer.payload == {"teams": []}
    (kept,) = observations.history(
        source=SOURCE,
        dataset="teams",
        request="https://example.invalid/league?view=mTeam",
    )
    assert kept.document == '{"teams":[]}'
