"""The versioned ESPN request profile and the transport's numeric policy.

ESPN publishes no quota, so the numbers here are conservative guesses rather
than measured limits.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RequestProfile:
    """The application headers ESPN's own web client sends. The `User-Agent`
    is the HTTP library's own, a client name ESPN's edge serves."""

    version: str
    fantasy_source: str
    fantasy_platform: str

    def headers(
        self, *, fantasy_filter: str | None = None, has_json_body: bool = False
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Fantasy-Source": self.fantasy_source,
            "X-Fantasy-Platform": self.fantasy_platform,
        }
        if fantasy_filter is not None:
            headers["X-Fantasy-Filter"] = fantasy_filter
        if has_json_body:
            headers["Content-Type"] = "application/json"
        return headers


CURRENT_PROFILE = RequestProfile(
    # Bump when any value below changes.
    version="2026-10-18",
    fantasy_source="kona",
    fantasy_platform="espn-fantasy-web",
)


@dataclass(frozen=True, slots=True)
class TransportPolicy:
    connect_timeout: float = 5.0
    read_timeout: float = 20.0
    write_timeout: float = 10.0
    pool_timeout: float = 5.0

    max_concurrency: int = 2
    sustained_requests_per_minute: float = 30.0
    # Held per process, and a process starts with the burst whole: a process
    # making a handful of reads makes them at once, and only a longer run of
    # reads is spaced to the sustained rate.
    burst_requests: int = 15

    max_attempts: int = 3
    backoff_initial: float = 0.5
    backoff_cap: float = 8.0

    # How long the adapter will block a caller on a server-directed delay. A
    # longer delay is still honoured; the caller is refused instead of waiting.
    max_server_directed_delay: float = 60.0

    # How long a caller waits on the refresh another one is already making
    # before asking for itself. Long enough to cover an ordinary read.
    refresh_wait: float = 5.0

    # Counted per failed operation, not per attempt.
    cooldown_after_failures: int = 3
    cooldown_duration: float = 300.0


DEFAULT_POLICY = TransportPolicy()
