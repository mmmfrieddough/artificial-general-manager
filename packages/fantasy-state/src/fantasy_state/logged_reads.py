"""A read cache that keeps what it replaces.

Every source read already passes through the cache, so this is where a record
of what a source said costs nothing: no consumer asks for it, no consumer can
forget to, and what goes unread simply goes unrecorded.
"""

import logging
import sqlite3

from espn_fantasy.transport import CachedRead, CacheKey, ReadCache

from .observations import SqliteObservations

_logger = logging.getLogger(__name__)


class LoggingReadCache:
    """One cache, writing through to the record beside it."""

    def __init__(
        self, cache: ReadCache, observations: SqliteObservations, *, source: str
    ) -> None:
        self._cache = cache
        self._observations = observations
        self._source = source

    def load(self, key: CacheKey) -> CachedRead | None:
        return self._cache.load(key)

    def store(self, key: CacheKey, *, document: str, etag: str | None) -> None:
        self._cache.store(key, document=document, etag=etag)
        try:
            self._observations.record(
                source=self._source,
                dataset=key.dataset,
                request=key.request,
                document=document,
            )
        except (OSError, sqlite3.Error) as failure:
            # Nothing reads this record to operate, so a caller that came here
            # for a source document gets one whatever the record does.
            _logger.warning("observation not recorded", extra={"detail": str(failure)})

    def renew(self, key: CacheKey) -> None:
        self._cache.renew(key)

    def invalidate(self, dataset: str) -> None:
        self._cache.invalidate(dataset)

    def claim_refresh(self, key: CacheKey) -> str | None:
        return self._cache.claim_refresh(key)

    def release_refresh(self, key: CacheKey, holder: str) -> None:
        self._cache.release_refresh(key, holder)
