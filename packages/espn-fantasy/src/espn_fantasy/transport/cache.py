"""What the adapter asks of a shared read cache, and nothing about how one stores it.

The implementation is supplied by whoever composes the adapter, so a
deployment can back this with a file several processes share while a
standalone consumer passes nothing at all.
"""

from dataclasses import dataclass
from typing import Protocol

CACHE_SOURCE = "espn-fantasy"
"""What this integration's documents are stored under, so every caller sharing
one cache namespaces them the same way."""


@dataclass(frozen=True, slots=True)
class CacheKey:
    """One exact request, since an `ETag` is only valid for the request that
    minted it: the same tag sent on a different view comes back `200`."""

    dataset: str
    request: str
    """The address and filter in full, so that a store keeping these can say
    what was asked for. How it is indexed is the store's own business."""


@dataclass(frozen=True, slots=True)
class CachedRead:
    document: str
    etag: str | None
    age: float
    """Seconds since ESPN last confirmed this document, which a `304` renews."""


class ReadCache(Protocol):
    def load(self, key: CacheKey) -> CachedRead | None: ...

    def store(self, key: CacheKey, *, document: str, etag: str | None) -> None: ...

    def renew(self, key: CacheKey) -> None:
        """Record that ESPN confirmed the stored document is still current."""

    def invalidate(self, dataset: str) -> None: ...

    def claim_refresh(self, key: CacheKey) -> str | None:
        """Take the refresh of this key, returning the holder token to release
        it with, or nothing where another caller holds an unexpired claim."""

    def release_refresh(self, key: CacheKey, holder: str) -> None: ...
