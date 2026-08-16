"""The shared ESPN HTTP adapter.

Every ESPN Fantasy call the project makes goes through this client (ADR 0023).
Callers name a semantic operation and get decoded JSON back; they never see a
header, a cookie, a status code they must interpret, or a retry decision.

Three behaviours here exist because getting them wrong is quiet rather than
loud. A write retried after an unknown outcome duplicates an ESPN transaction
(`NFR-REL-010`), so only `GET` is ever retried automatically. A `403` is
ambiguous — a broad one in April 2024 turned out to be an endpoint migration —
so it never travels as evidence of a bad credential (`NFR-REL-007`, ADR 0022).
And telemetry crosses into logs the owner reads, so it carries an operation
name rather than a URL and never touches the cookies (`NFR-OBS-006`).
"""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from ..credentials import CredentialProvider
from .policy import CURRENT_PROFILE, DEFAULT_POLICY, RequestProfile, TransportPolicy

_logger = logging.getLogger(__name__)


class EspnTransportError(Exception):
    """Base for every failure the adapter itself raises.

    Its message names the operation and nothing else: no URL, no query, and no
    credential material.
    """

    def __init__(self, operation: str, message: str) -> None:
        super().__init__(f"{operation}: {message}")
        self.operation = operation


class EspnStatusError(EspnTransportError):
    """ESPN answered with a status the adapter will not retry or interpret.

    A `403` arrives here. Classifying it as expiry, a bot control, or an
    endpoint migration needs the credential-health evidence in ADR 0022.
    """

    def __init__(self, operation: str, status_code: int) -> None:
        super().__init__(operation, f"ESPN returned HTTP {status_code}")
        self.status_code = status_code


class EspnUnavailableError(EspnTransportError):
    """A retry-safe failure that outlived its attempts, or a write that had none."""

    def __init__(
        self, operation: str, message: str, status_code: int | None = None
    ) -> None:
        super().__init__(operation, message)
        self.status_code = status_code


class EspnCooldownError(EspnTransportError):
    """Refused locally rather than sent: ESPN asked for a wait and got one.

    Raised both when repeated resistance has cooled the whole client down and
    when one operation is still inside a delay ESPN directed. `retry_after`
    says when asking again is allowed.
    """

    def __init__(self, operation: str, retry_after: float) -> None:
        super().__init__(operation, f"waiting another {retry_after:.0f}s before asking")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class RequestTelemetry:
    """One attempt, described in terms safe to log."""

    operation: str
    method: str
    attempt: int
    outcome: str
    status_code: int | None
    latency_seconds: float
    response_bytes: int | None
    retry_reason: str | None
    server_directed_delay: float | None
    cooldown_active: bool
    profile_version: str


type TelemetrySink = Callable[[RequestTelemetry], None]


def _log_telemetry(record: RequestTelemetry) -> None:
    fields = asdict(record)
    # Also rendered into the message: the deployed handler is the service's to
    # configure, and under an unconfigured one `extra` alone prints nothing.
    _logger.info(
        "espn transport %s",
        " ".join(f"{name}={value}" for name, value in fields.items()),
        extra={"espn_transport": fields},
    )


class _RequestBudget:
    """A token bucket holding one client to a sustained request rate."""

    def __init__(
        self,
        policy: TransportPolicy,
        monotonic: Callable[[], float],
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._rate = policy.sustained_requests_per_minute / 60.0
        self._capacity = float(policy.burst_requests)
        self._tokens = float(policy.burst_requests)
        self._monotonic = monotonic
        self._sleep = sleep
        self._updated = monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = self._monotonic()
                self._tokens = min(
                    self._capacity, self._tokens + (now - self._updated) * self._rate
                )
                self._updated = now
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                wait = (1.0 - self._tokens) / self._rate
            await self._sleep(wait)


def _parse_retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip()
    try:
        return max(0.0, float(int(value)))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def _parse_polling_interval(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    return seconds if seconds > 0 else None


def _is_retryable(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


def _is_resistance(status_code: int) -> bool:
    """Whether a status counts toward the cooldown that stops the adapter probing."""
    return status_code == 403 or _is_retryable(status_code)


class EspnHttpClient:
    """The one owner of ESPN Fantasy transport policy."""

    def __init__(
        self,
        *,
        credentials: CredentialProvider,
        profile: RequestProfile = CURRENT_PROFILE,
        policy: TransportPolicy = DEFAULT_POLICY,
        telemetry: TelemetrySink = _log_telemetry,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._credentials = credentials
        self._profile = profile
        self._policy = policy
        self._telemetry = telemetry
        self._sleep = sleep
        self._monotonic = monotonic
        self._concurrency = asyncio.Semaphore(policy.max_concurrency)
        self._budget = _RequestBudget(policy, monotonic, sleep)
        self._consecutive_resistance = 0
        self._cooldown_until: float | None = None
        self._earliest_next: dict[str, float] = {}
        self._client = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(
                connect=policy.connect_timeout,
                read=policy.read_timeout,
                write=policy.write_timeout,
                pool=policy.pool_timeout,
            ),
        )

    async def get_json(
        self,
        *,
        operation: str,
        url: str,
        params: Mapping[str, Any] | None = None,
        fantasy_filter: str | None = None,
    ) -> Any:
        return await self._request_json(
            operation=operation,
            method="GET",
            url=url,
            params=params,
            fantasy_filter=fantasy_filter,
        )

    async def post_json(
        self,
        *,
        operation: str,
        url: str,
        json_body: Any,
        params: Mapping[str, Any] | None = None,
    ) -> Any:
        return await self._request_json(
            operation=operation,
            method="POST",
            url=url,
            params=params,
            json_body=json_body,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(
        self, *, fantasy_filter: str | None, has_json_body: bool
    ) -> dict[str, str]:
        credentials = self._credentials()
        headers = self._profile.headers(
            fantasy_filter=fantasy_filter, has_json_body=has_json_body
        )
        # Setting `Cookie` explicitly is also what keeps httpx's jar out of the
        # request: `http.cookiejar` declines to add its own header when one is
        # already present, so a `Set-Cookie` ESPN returns is never sent back.
        headers["Cookie"] = f"SWID={credentials.swid}; espn_s2={credentials.espn_s2}"
        return headers

    def _raise_if_cooling_down(self, operation: str) -> None:
        if self._cooldown_until is None:
            return
        remaining = self._cooldown_until - self._monotonic()
        if remaining > 0:
            raise EspnCooldownError(operation, remaining)
        self._cooldown_until = None
        self._consecutive_resistance = 0

    def _record_resistance(self) -> None:
        self._consecutive_resistance += 1
        if self._consecutive_resistance >= self._policy.cooldown_after_failures:
            self._cooldown_until = self._monotonic() + self._policy.cooldown_duration

    async def _honour_operation_pacing(self, operation: str) -> None:
        earliest = self._earliest_next.get(operation)
        if earliest is None:
            return
        wait = earliest - self._monotonic()
        if wait <= 0:
            return
        if wait > self._policy.max_server_directed_delay:
            raise EspnCooldownError(operation, wait)
        await self._sleep(wait)

    def _pace_operation(self, operation: str, seconds: float) -> None:
        self._earliest_next[operation] = self._monotonic() + seconds

    def _backoff_delay(self, attempt: int) -> float:
        ceiling = min(
            self._policy.backoff_cap,
            self._policy.backoff_initial * (1 << (attempt - 1)),
        )
        half = ceiling / 2
        return half + random.uniform(0.0, half)

    def _emit(
        self,
        *,
        operation: str,
        method: str,
        attempt: int,
        outcome: str,
        latency: float,
        status_code: int | None = None,
        response_bytes: int | None = None,
        retry_reason: str | None = None,
        server_directed_delay: float | None = None,
    ) -> None:
        self._telemetry(
            RequestTelemetry(
                operation=operation,
                method=method,
                attempt=attempt,
                outcome=outcome,
                status_code=status_code,
                latency_seconds=latency,
                response_bytes=response_bytes,
                retry_reason=retry_reason,
                server_directed_delay=server_directed_delay,
                cooldown_active=self._cooldown_until is not None,
                profile_version=self._profile.version,
            )
        )

    async def _request_json(
        self,
        *,
        operation: str,
        method: str,
        url: str,
        params: Mapping[str, Any] | None = None,
        fantasy_filter: str | None = None,
        json_body: Any = None,
    ) -> Any:
        retry_safe = method == "GET"
        attempt = 0
        while True:
            attempt += 1
            # Re-checked per attempt: a concurrent operation can cool the
            # client down mid-retry, and continuing would keep knocking after
            # the decision to stop.
            self._raise_if_cooling_down(operation)
            await self._honour_operation_pacing(operation)
            await self._budget.acquire()

            try:
                async with self._concurrency:
                    started = self._monotonic()
                    response = await self._client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=self._headers(
                            fantasy_filter=fantasy_filter,
                            has_json_body=json_body is not None,
                        ),
                    )
                    latency = self._monotonic() - started
            except httpx.HTTPError as exc:
                latency = self._monotonic() - started
                reason = type(exc).__name__
                if retry_safe and attempt < self._policy.max_attempts:
                    self._emit(
                        operation=operation,
                        method=method,
                        attempt=attempt,
                        outcome="transient",
                        latency=latency,
                        retry_reason=reason,
                    )
                    await self._sleep(self._backoff_delay(attempt))
                    continue
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="failed",
                    latency=latency,
                    retry_reason=reason,
                )
                self._record_resistance()
                raise EspnUnavailableError(
                    operation, f"transport failure ({reason})"
                ) from exc

            status = response.status_code

            if response.is_success:
                self._consecutive_resistance = 0
                interval = _parse_polling_interval(
                    response.headers.get("Polling-Interval")
                )
                if interval is not None:
                    self._pace_operation(operation, interval)
                try:
                    # A write that carries nothing back is still a write that
                    # happened; decoding an empty body would report it failed.
                    payload = response.json() if response.content else None
                except ValueError as exc:
                    self._emit(
                        operation=operation,
                        method=method,
                        attempt=attempt,
                        outcome="failed",
                        latency=latency,
                        status_code=status,
                        response_bytes=len(response.content),
                        retry_reason="non-JSON body",
                        server_directed_delay=interval,
                    )
                    raise EspnTransportError(
                        operation, "ESPN returned a non-JSON body"
                    ) from exc
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="ok",
                    latency=latency,
                    status_code=status,
                    response_bytes=len(response.content),
                    server_directed_delay=interval,
                )
                return payload

            server_delay = _parse_retry_after(response.headers.get("Retry-After"))
            if server_delay is not None:
                # Recorded as well as slept on, so a directive longer than this
                # call is willing to wait still binds the next one.
                self._pace_operation(operation, server_delay)

            retryable = (
                retry_safe
                and _is_retryable(status)
                and attempt < self._policy.max_attempts
                and (
                    server_delay is None
                    or server_delay <= self._policy.max_server_directed_delay
                )
            )
            if retryable:
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="transient",
                    latency=latency,
                    status_code=status,
                    response_bytes=len(response.content),
                    retry_reason=f"status {status}",
                    server_directed_delay=server_delay,
                )
                await self._sleep(
                    server_delay
                    if server_delay is not None
                    else self._backoff_delay(attempt)
                )
                continue

            self._emit(
                operation=operation,
                method=method,
                attempt=attempt,
                outcome="failed",
                latency=latency,
                status_code=status,
                response_bytes=len(response.content),
                retry_reason=f"status {status}",
                server_directed_delay=server_delay,
            )
            if _is_resistance(status):
                self._record_resistance()
            if _is_retryable(status):
                raise EspnUnavailableError(
                    operation, f"ESPN returned HTTP {status}", status_code=status
                )
            raise EspnStatusError(operation, status)
