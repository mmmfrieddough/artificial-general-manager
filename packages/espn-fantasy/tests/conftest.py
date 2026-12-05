from collections.abc import Callable, Coroutine

import httpx
import pytest
from espn_fantasy import CredentialProvider, EspnCredentials
from espn_fantasy.transport import (
    CachedRead,
    CacheKey,
    EspnHttpClient,
    ReadCache,
    RequestTelemetry,
    TransportPolicy,
)

SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
ESPN_S2 = "SECRETESPNS2VALUE"


@pytest.fixture
def anyio_backend() -> str:
    # asyncio only: the adapter's semaphore and lock are asyncio primitives, so
    # parametrizing this over trio the way anyio's docs suggest fails on the
    # first request.
    return "asyncio"


class FakeClock:
    """A clock the tests move, so backoff and cooldown cost no wall time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        # A wait this reading cannot absorb hangs a caller that recomputes it,
        # and no timeout reaches one that never yields.
        assert self.now + seconds > self.now, (
            f"a {seconds}s wait does not move the clock"
        )
        self.slept.append(seconds)
        self.now += seconds


type MockHandler = (
    Callable[[httpx.Request], httpx.Response]
    | Callable[[httpx.Request], Coroutine[None, None, httpx.Response]]
)


def _test_pair() -> EspnCredentials:
    return EspnCredentials(swid=SWID, espn_s2=ESPN_S2)


def build_client(
    handler: MockHandler,
    *,
    clock: FakeClock,
    policy: TransportPolicy | None = None,
    telemetry: Callable[[RequestTelemetry], None] | None = None,
    cache: ReadCache | None = None,
    credentials: CredentialProvider | None = _test_pair,
) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=credentials,
        policy=policy if policy is not None else TransportPolicy(),
        cache=cache,
        transport=httpx.MockTransport(handler),
        telemetry=telemetry if telemetry is not None else (lambda record: None),
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )


class FakeCache:
    """The shared file, in a dictionary, with the same expiry the file has."""

    def __init__(self, now: Callable[[], float], *, lease: float = 30.0) -> None:
        self._now = now
        self._lease = lease
        self.documents: dict[CacheKey, tuple[str, str | None, float]] = {}
        self.leases: dict[CacheKey, float] = {}

    def load(self, key: CacheKey) -> CachedRead | None:
        held = self.documents.get(key)
        if held is None:
            return None
        document, etag, retrieved_at = held
        return CachedRead(document=document, etag=etag, age=self._now() - retrieved_at)

    def store(self, key: CacheKey, *, document: str, etag: str | None) -> None:
        self.documents[key] = (document, etag, self._now())

    def renew(self, key: CacheKey) -> None:
        document, etag, _ = self.documents[key]
        self.documents[key] = (document, etag, self._now())

    def invalidate(self, dataset: str) -> None:
        for key in [key for key in self.documents if key.dataset == dataset]:
            del self.documents[key]

    def claim_refresh(self, key: CacheKey) -> str | None:
        if self.leases.get(key, 0.0) > self._now():
            return None
        self.leases[key] = self._now() + self._lease
        return "holder"

    def release_refresh(self, key: CacheKey, holder: str) -> None:
        del self.leases[key]
