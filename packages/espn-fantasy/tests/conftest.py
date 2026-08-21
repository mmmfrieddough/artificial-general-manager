from collections.abc import Callable, Coroutine

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import EspnHttpClient, RequestTelemetry, TransportPolicy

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


def build_client(
    handler: MockHandler,
    *,
    clock: FakeClock,
    policy: TransportPolicy | None = None,
    telemetry: Callable[[RequestTelemetry], None] | None = None,
) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=lambda: EspnCredentials(swid=SWID, espn_s2=ESPN_S2),
        policy=policy if policy is not None else TransportPolicy(),
        transport=httpx.MockTransport(handler),
        telemetry=telemetry if telemetry is not None else (lambda record: None),
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )
