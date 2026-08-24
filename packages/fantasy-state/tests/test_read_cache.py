"""The store behind the cache, whose failures are all quiet ones: an answer
returned after it expired, a claim that never frees a key, and two processes
that turn out not to be sharing anything.
"""

from pathlib import Path

import pytest
from espn_fantasy.transport import CacheKey, ReadCache
from fantasy_state import SqliteReadCache, connect, open_read_cache

SOURCE = "espn-fantasy"
KEY = CacheKey(dataset="league", request="04c9")
OTHER = CacheKey(dataset="rosters", request="7f31")


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def open_cache(path: Path, clock: Clock, **kwargs: float) -> SqliteReadCache:
    return SqliteReadCache(connect(path), source=SOURCE, now=clock, **kwargs)


def test_a_document_one_caller_stored_is_read_by_another_process(
    tmp_path: Path, clock: Clock
) -> None:
    path = tmp_path / "state.sqlite3"
    writer = open_cache(path, clock)
    writer.store(KEY, document='{"id": 1}', etag='W/"abc"')

    reader = open_cache(path, clock)
    held = reader.load(KEY)

    assert held is not None
    assert (held.document, held.etag, held.age) == ('{"id": 1}', 'W/"abc"', 0.0)


def test_a_document_past_the_cache_lifetime_is_neither_returned_nor_kept(
    tmp_path: Path, clock: Clock
) -> None:
    path = tmp_path / "state.sqlite3"
    cache = open_cache(path, clock, lifetime=100.0)
    cache.store(KEY, document='{"id": 1}', etag=None)

    clock.now += 101.0
    assert cache.load(KEY) is None

    # Any later store sweeps what expired, so a cache willing to accept an old
    # document finds the row gone rather than merely too old.
    cache.store(OTHER, document='{"id": 2}', etag=None)
    forgiving = open_cache(path, clock, lifetime=10_000.0)
    assert forgiving.load(KEY) is None


def test_a_confirmed_document_is_current_again(tmp_path: Path, clock: Clock) -> None:
    cache = open_cache(tmp_path / "state.sqlite3", clock)
    cache.store(KEY, document='{"id": 1}', etag='W/"abc"')

    clock.now += 300.0
    cache.renew(KEY)
    held = cache.load(KEY)

    assert held is not None
    assert (held.age, held.etag) == (0.0, 'W/"abc"')


def test_invalidating_a_dataset_leaves_the_others_alone(
    tmp_path: Path, clock: Clock
) -> None:
    cache = open_cache(tmp_path / "state.sqlite3", clock)
    cache.store(KEY, document='{"id": 1}', etag=None)
    cache.store(OTHER, document='{"id": 2}', etag=None)

    cache.invalidate(KEY.dataset)

    assert cache.load(KEY) is None
    assert cache.load(OTHER) is not None


def test_one_claim_on_a_key_holds_off_every_other_caller(
    tmp_path: Path, clock: Clock
) -> None:
    path = tmp_path / "state.sqlite3"
    holder = open_cache(path, clock).claim_refresh(KEY)
    other = open_cache(path, clock)

    assert holder is not None
    assert other.claim_refresh(KEY) is None
    assert other.claim_refresh(OTHER) is not None


def test_a_released_claim_frees_the_key(tmp_path: Path, clock: Clock) -> None:
    cache = open_cache(tmp_path / "state.sqlite3", clock)
    holder = cache.claim_refresh(KEY)

    assert holder is not None
    cache.release_refresh(KEY, holder)
    assert cache.claim_refresh(KEY) is not None


def test_a_claim_expires_so_a_killed_process_does_not_hold_a_key(
    tmp_path: Path, clock: Clock
) -> None:
    cache = open_cache(tmp_path / "state.sqlite3", clock, lease=30.0)
    abandoned = cache.claim_refresh(KEY)

    clock.now += 31.0
    successor = cache.claim_refresh(KEY)

    assert successor is not None
    # The claim it lost is not its own to release, and releasing it anyway
    # would let a third caller start a refresh already under way.
    assert abandoned is not None
    cache.release_refresh(KEY, abandoned)
    assert cache.claim_refresh(KEY) is None


def test_the_sqlite_cache_is_what_the_adapter_asks_for(tmp_path: Path) -> None:
    cache: ReadCache = open_read_cache(tmp_path / "state.sqlite3", source=SOURCE)
    cache.store(KEY, document="{}", etag=None)

    assert cache.load(KEY) is not None
