"""The record going missing without the read that fed it going missing too."""

from pathlib import Path

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import CacheKey, EspnHttpClient
from fantasy_state import LoggingReadCache, open_observations, open_read_cache
from fantasy_state.observations import SqliteObservations

pytestmark = pytest.mark.anyio

KEY = CacheKey(dataset="players", request="https://example.invalid/players?week=3")
SOURCE = "espn-fantasy"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class FailingObservations:
    def record(self, **_: object) -> None:
        raise OSError("no space left on device")


def logged(tmp_path: Path) -> tuple[LoggingReadCache, SqliteObservations]:
    observations = open_observations(tmp_path / "observations.sqlite3", source=SOURCE)
    cache = open_read_cache(tmp_path / "state.sqlite3", source=SOURCE)
    return LoggingReadCache(cache, observations), observations


def test_a_document_the_cache_takes_is_recorded_without_being_asked(
    tmp_path: Path,
) -> None:
    cache, observations = logged(tmp_path)

    cache.store(KEY, document='{"players": []}', etag=None)

    kept = observations.history(dataset=KEY.dataset, request=KEY.request)
    assert [entry.document for entry in kept] == ['{"players": []}']
    assert cache.load(KEY) is not None


def test_a_record_that_cannot_be_written_does_not_cost_the_read(
    tmp_path: Path,
) -> None:
    # Every source read passes through here, so a full disk under the record
    # would take out every ESPN read in the installation with it.
    inner = open_read_cache(tmp_path / "state.sqlite3", source=SOURCE)
    cache = LoggingReadCache(inner, FailingObservations())  # type: ignore[arg-type]

    cache.store(KEY, document='{"players": []}', etag=None)

    stored = inner.load(KEY)
    assert stored is not None
    assert stored.document == '{"players": []}'


async def test_an_ordinary_read_feeds_the_record_without_the_reader_knowing(
    tmp_path: Path,
) -> None:
    # The whole point of composing this under the cache: a consumer asks a
    # source a question for its own reasons and the record fills anyway.
    cache, observations = logged(tmp_path)
    http = EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="S2"),
        cache=cache,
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
        dataset="teams", request="https://example.invalid/league?view=mTeam"
    )
    # The readable request, not a digest: a reader months later has to be able
    # to tell which week a stored figure belonged to.
    assert kept.document == '{"teams":[]}'
