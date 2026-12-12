"""The shared HTTP adapter for the published pages this project reads.

These pages carry no `ETag`, no `Last-Modified`, and ignore
`If-Modified-Since`, so there is no conditional request to make: every
retrieval transfers the whole document, and the cache is the only thing
between two callers and two transfers.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

# The cache contract is written for a source that revalidates and lives with
# the one that does. Nothing here revalidates, so `etag` is always absent and
# `renew` is never called.
from espn_fantasy.transport import CachedRead, CacheKey, ReadCache
from fantasy_state import open_read_cache, state_path

_logger = logging.getLogger(__name__)

READ_TIMEOUT = 30.0
"""Seconds to wait for the body, sized well above the six an origin miss takes."""

CACHE_SOURCE = "fantasy-data"
"""What this integration's documents are stored under. Each reader separates
itself by dataset beneath it, so one client serves them all."""

REFRESH_POLL = 0.25
REFRESH_WAIT = 10.0
"""Seconds to wait on another caller's retrieval before giving up and asking
for the page directly. Longer than a hit and shorter than two misses."""


class SourceError(Exception):
    """Base for every failure the adapter raises itself.

    The message names the operation and nothing else: no address, no query.
    """

    def __init__(self, operation: str, message: str) -> None:
        super().__init__(f"{operation}: {message}")
        self.operation = operation


class SourceUnavailableError(SourceError):
    """The provider gave no usable answer."""


class SourceUnreadableError(SourceUnavailableError):
    """The provider answered with something other than what was asked for."""


class SourceUnreachableError(SourceUnavailableError):
    """The provider did not answer at all."""


class Redirected(SourceError):
    """The provider answered with a redirect, which only a client that does
    not follow them sees."""

    def __init__(self, operation: str, location: str) -> None:
        super().__init__(operation, "the provider redirected")
        self.location = location


@dataclass(frozen=True, slots=True)
class Document:
    text: str
    age: float
    """Seconds since the provider served this body."""


class PageClient:
    """Retrieves published pages, sharing what it retrieves with every other
    process holding the same cache."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        cache: ReadCache | None = None,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._cache = cache
        self._sleep = sleep

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_page(
        self,
        *,
        operation: str,
        dataset: str,
        url: str,
        max_age: float,
    ) -> Document:
        """`max_age` is how old a body the caller will accept without the
        provider being asked again."""
        if self._cache is None:
            return Document(text=await self._fetch(operation, url), age=0.0)

        key = CacheKey(dataset=dataset, request=url)
        cached = self._cache.load(key)
        if cached is not None and cached.age <= max_age:
            return Document(text=cached.document, age=cached.age)

        holder = self._cache.claim_refresh(key)
        if holder is None:
            shared = await self._wait_for_refresh(self._cache, key, max_age)
            if shared is not None:
                return Document(text=shared.document, age=shared.age)
        try:
            body = await self._fetch(operation, url)
            self._cache.store(key, document=body, etag=None)
        finally:
            if holder is not None:
                self._cache.release_refresh(key, holder)
        return Document(text=body, age=0.0)

    async def _wait_for_refresh(
        self, cache: ReadCache, key: CacheKey, max_age: float
    ) -> CachedRead | None:
        if max_age <= 0.0:
            return None
        waited = 0.0
        while waited < REFRESH_WAIT:
            await self._sleep(REFRESH_POLL)
            waited += REFRESH_POLL
            shared = cache.load(key)
            if shared is not None and shared.age <= max_age:
                return shared
        return None

    async def _fetch(self, operation: str, url: str) -> str:
        try:
            response = await self._client.get(url)
        except httpx.HTTPError as failed:
            _logger.warning("%s: %s", operation, type(failed).__name__)
            raise SourceUnreachableError(
                operation, "the provider could not be reached"
            ) from None
        if response.has_redirect_location:
            raise Redirected(operation, response.headers["location"])
        if response.status_code != httpx.codes.OK:
            raise SourceUnavailableError(
                operation, f"the provider returned HTTP {response.status_code}"
            )
        return response.text


SITE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"


def open_client(
    cache: ReadCache | None = None, *, follow_redirects: bool = True
) -> PageClient:
    return PageClient(
        httpx.AsyncClient(
            timeout=httpx.Timeout(READ_TIMEOUT), follow_redirects=follow_redirects
        ),
        cache,
    )


def open_shared_client() -> PageClient:
    """The installation's shared cache, with no observation record beneath it,
    so each page is kept only as its latest copy."""
    return open_client(open_read_cache(state_path(), source=CACHE_SOURCE))
