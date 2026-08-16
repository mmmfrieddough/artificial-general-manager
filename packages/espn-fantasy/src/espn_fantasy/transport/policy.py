"""The versioned ESPN request profile and the transport's numeric policy.

ADR 0023 makes this the single place ESPN wire policy is written down. ESPN
Fantasy MCP, Fantasy Events, and current-reference preparation call the adapter
rather than assembling headers, cookies, or retry rules of their own
(`NFR-MNT-011`).

The profile is versioned because it is a dated claim about somebody else's
software (`NFR-MNT-004`). Its header set is the first-party Fantasy client
behaviour observed on July 29, 2026 and recorded in
`docs/research/espn-api-traffic-policy.md`; its `User-Agent` was pinned to the
then-current Chrome stable release on the profile date. What the profile
deliberately omits matters as much as what it sends: fabricated navigation,
client-hint, fetch-metadata, priority, and transport headers would assemble an
internally inconsistent fingerprint without buying any known compatibility.

The numbers below are conservative starting points, not discovered limits.
ESPN publishes no quota and `OQ-ESPN-04` keeps the figures open for calibration
against the real workload; searching for a blocking threshold is prohibited.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RequestProfile:
    """One stable browser-compatible identity, refreshed as maintenance."""

    version: str
    user_agent: str
    fantasy_source: str
    fantasy_platform: str

    def headers(
        self, *, fantasy_filter: str | None = None, has_json_body: bool = False
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
            "X-Fantasy-Source": self.fantasy_source,
            "X-Fantasy-Platform": self.fantasy_platform,
        }
        if fantasy_filter is not None:
            headers["X-Fantasy-Filter"] = fantasy_filter
        if has_json_body:
            headers["Content-Type"] = "application/json"
        return headers


CURRENT_PROFILE = RequestProfile(
    version="2026-08-16",
    user_agent=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
    ),
    fantasy_source="kona",
    fantasy_platform="espn-fantasy-web",
)


@dataclass(frozen=True, slots=True)
class TransportPolicy:
    """Timeouts, budget, retry, and cooldown figures for one process."""

    connect_timeout: float = 5.0
    read_timeout: float = 20.0
    write_timeout: float = 10.0
    pool_timeout: float = 5.0

    max_concurrency: int = 2
    sustained_requests_per_minute: float = 30.0
    burst_requests: int = 5

    max_attempts: int = 3
    backoff_initial: float = 0.5
    backoff_cap: float = 8.0

    # How long the adapter will block a caller on a server-directed delay. A
    # longer instruction is still honoured in full — the operation stays paced
    # and the caller is refused immediately, rather than either stalling for
    # minutes or, worse, returning to ESPN sooner than it asked.
    max_server_directed_delay: float = 60.0

    # Counted per failed operation rather than per attempt, so that exhausting
    # one read's retries on a single blip does not black the process out.
    cooldown_after_failures: int = 3
    cooldown_duration: float = 300.0


DEFAULT_POLICY = TransportPolicy()
