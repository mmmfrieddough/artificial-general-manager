"""The shared ESPN HTTP adapter."""

import asyncio
import http.cookiejar
import json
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
from .cache import CachedRead, CacheKey, ReadCache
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


@dataclass(frozen=True, slots=True)
class EspnErrorEnvelope:
    """The error object ESPN sends with a refusal it made itself."""

    messages: tuple[str, ...]
    error_type: str | None
    """ESPN's own name for the refusal. Not every one carries it: a payload it
    cannot parse comes back with `messages` alone."""


class EspnStatusError(EspnTransportError):
    """ESPN answered with a status the adapter will not retry or interpret.

    A `403` arrives here. Classifying it as expiry, a bot control, or an
    endpoint migration needs separate credential-health evidence, which the
    status code on its own does not supply.

    `error` is nothing where the refusal never reached ESPN's own service.
    """

    def __init__(
        self, operation: str, status_code: int, error: EspnErrorEnvelope | None
    ) -> None:
        super().__init__(operation, f"ESPN returned HTTP {status_code}")
        self.status_code = status_code
        self.error = error

    @property
    def detail(self) -> str | None:
        """What ESPN said about the refusal, in its own words, where it said
        anything. The only channel on a surface whose types are undecoded."""
        if self.error is None or not self.error.messages:
            return None
        return " ".join(self.error.messages)


class EspnUnavailableError(EspnTransportError):
    """ESPN gave no usable answer: retries exhausted, a write that had none, a
    body that would not decode, or a success whose body omits what was asked
    for.
    """

    def __init__(
        self, operation: str, message: str, status_code: int | None = None
    ) -> None:
        super().__init__(operation, message)
        self.status_code = status_code


class EspnUnreadableError(EspnUnavailableError):
    """ESPN answered, and the answer was not in a shape this understands.

    A subclass because a caller weighing whether a request landed cannot tell
    the two apart and should keep treating both as unanswered. A caller
    reporting *why* can: the status was a success, so the credentials worked
    and the upstream is healthy, and no retry will change the outcome.
    """


class EspnCooldownError(EspnTransportError):
    """Refused locally rather than sent: the adapter is holding back.

    Raised both when repeated resistance has cooled the whole client down and
    when one operation is still inside a delay ESPN directed.
    """

    def __init__(self, operation: str, retry_after: float) -> None:
        super().__init__(operation, f"waiting another {retry_after:.0f}s before asking")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class Answer:
    """A read's body, and how long ago ESPN last stood behind it."""

    payload: Any
    age: float
    """Seconds since ESPN last confirmed these values, which a `304` renews.
    Zero where this call is what confirmed them."""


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
    _logger.info("espn transport", extra={"espn_transport": asdict(record)})


# Seconds. A wait too small for the clock to add to its own reading leaves
# `acquire` recomputing the same wait forever.
_MINIMUM_WAIT = 0.001

# Seconds between looks at what another caller is retrieving. Short enough that
# waiting costs less than the request it stands in for.
_REFRESH_POLL = 0.25


_NOT_MODIFIED = object()
"""ESPN's answer that the document already stored still stands."""


@dataclass(frozen=True, slots=True)
class _CacheContext:
    cache: ReadCache
    key: CacheKey
    etag: str | None


def _cache_key(
    operation: str,
    url: str,
    params: Mapping[str, Any] | None,
    fantasy_filter: str | None,
) -> CacheKey:
    request = str(httpx.URL(url, params=params))
    if fantasy_filter is not None:
        request = f"{request}\n{fantasy_filter}"
    return CacheKey(dataset=operation, request=request)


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
                wait = max(_MINIMUM_WAIT, (1.0 - self._tokens) / self._rate)
            await self._sleep(wait)


def _parse_retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip()
    try:
        # Integer delta-seconds only: a bare `float` would also accept `inf`,
        # parking every operation forever.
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
        seconds = int(value.strip())
    except ValueError:
        return None
    return float(seconds) if seconds > 0 else None


def _error_envelope(response: httpx.Response) -> EspnErrorEnvelope | None:
    """ESPN's error object, which an edge or a maintenance page does not send.

    Nothing here raises. A refusal answered in HTML is still a refusal, and
    replacing its status with a decoding failure would lose the one fact the
    caller had.
    """
    try:
        body = response.json()
        messages = tuple(str(message) for message in body["messages"])
    except (ValueError, KeyError, TypeError):
        return None
    try:
        error_type = body["details"][0]["type"]
    except (KeyError, IndexError, TypeError):
        error_type = None
    return EspnErrorEnvelope(
        messages=messages,
        error_type=error_type if isinstance(error_type, str) else None,
    )


def _is_retryable(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


def _is_resistance(status_code: int) -> bool:
    """Whether a status counts toward the cooldown that stops the adapter probing."""
    return status_code == 403 or _is_retryable(status_code)


class EspnHttpClient:
    """`credentials` of nothing reads without logging in, for what ESPN serves
    anyone, such as its league template."""

    def __init__(
        self,
        *,
        credentials: CredentialProvider | None,
        profile: RequestProfile = CURRENT_PROFILE,
        policy: TransportPolicy = DEFAULT_POLICY,
        telemetry: TelemetrySink = _log_telemetry,
        cache: ReadCache | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._credentials = credentials
        self._profile = profile
        self._policy = policy
        self._telemetry = telemetry
        self._cache = cache
        self._sleep = sleep
        self._monotonic = monotonic
        self._concurrency = asyncio.Semaphore(policy.max_concurrency)
        self._budget = _RequestBudget(policy, monotonic, sleep)
        self._consecutive_resistance = 0
        self._cooldown_until: float | None = None
        self._earliest_next: dict[CacheKey, float] = {}
        self._earliest_any = 0.0
        self._client = httpx.AsyncClient(
            transport=transport,
            # Nothing ESPN sets is kept, so a request carries the pair the client
            # was given and nothing else. A jar rather than `httpx.Cookies`,
            # which copies one into a jar of its own and drops the policy.
            cookies=http.cookiejar.CookieJar(
                policy=http.cookiejar.DefaultCookiePolicy(allowed_domains=())
            ),
            limits=httpx.Limits(max_connections=policy.max_concurrency),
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
        max_age: float = 0.0,
    ) -> Answer:
        """`max_age` is how old an answer the caller will accept without ESPN
        being asked again. Nothing is reused past it, and with no cache
        composed in, nothing is reused at all."""
        if self._cache is None:
            payload = await self._request_json(
                operation=operation,
                method="GET",
                url=url,
                params=params,
                fantasy_filter=fantasy_filter,
            )
            return Answer(payload=payload, age=0.0)

        key = _cache_key(operation, url, params, fantasy_filter)
        cached = self._cache.load(key)
        if cached is not None and cached.age <= max_age:
            self._emit_local(operation, "cached", cached.document)
            return Answer(payload=json.loads(cached.document), age=cached.age)

        holder = self._cache.claim_refresh(key)
        if holder is None:
            # Another caller is already asking for this exact request, and its
            # answer is worth more than a second identical one.
            shared = await self._wait_for_refresh(self._cache, key, max_age)
            if shared is not None:
                self._emit_local(operation, "coalesced", shared.document)
                return Answer(payload=json.loads(shared.document), age=shared.age)

        try:
            payload = await self._request_json(
                operation=operation,
                method="GET",
                url=url,
                params=params,
                fantasy_filter=fantasy_filter,
                cached=_CacheContext(
                    cache=self._cache,
                    key=key,
                    etag=None if cached is None else cached.etag,
                ),
            )
        finally:
            if holder is not None:
                self._cache.release_refresh(key, holder)

        if payload is not _NOT_MODIFIED:
            return Answer(payload=payload, age=0.0)
        if cached is None:
            raise EspnUnavailableError(
                operation, "ESPN answered an unconditional request with HTTP 304"
            )
        # The confirmation renewed the stored document, so it is as current as
        # one ESPN had just sent.
        return Answer(payload=json.loads(cached.document), age=0.0)

    async def _wait_for_refresh(
        self, cache: ReadCache, key: CacheKey, max_age: float
    ) -> CachedRead | None:
        """What another caller is retrieving, once it has stored it.

        Nothing it stores is new enough for a caller that accepts only what
        ESPN says now, and past the bound this caller asks for itself rather
        than waiting on a refresh that may never land.
        """
        if max_age <= 0.0:
            return None
        waited = 0.0
        while waited < self._policy.refresh_wait:
            await self._sleep(_REFRESH_POLL)
            waited += _REFRESH_POLL
            shared = cache.load(key)
            if shared is not None and shared.age <= max_age:
                return shared
        return None

    def invalidate(self, dataset: str) -> None:
        """Drop what is held for one dataset, so the next read asks ESPN."""
        if self._cache is not None:
            self._cache.invalidate(dataset)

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
        self,
        *,
        fantasy_filter: str | None,
        has_json_body: bool,
        if_none_match: str | None = None,
    ) -> dict[str, str]:
        headers = self._profile.headers(
            fantasy_filter=fantasy_filter, has_json_body=has_json_body
        )
        if self._credentials is not None:
            credentials = self._credentials()
            headers["Cookie"] = (
                f"SWID={credentials.swid}; espn_s2={credentials.espn_s2}"
            )
        if if_none_match is not None:
            headers["If-None-Match"] = if_none_match
        return headers

    def _note_pacing(self, request: CacheKey, response: httpx.Response) -> float | None:
        """A delay ESPN directed before this exact request is polled again.

        Another page of the same feed is a different request rather than a
        repeat of this one, so it is not held back.
        """
        interval = _parse_polling_interval(response.headers.get("Polling-Interval"))
        if interval is not None:
            self._earliest_next[request] = self._monotonic() + interval
        return interval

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

    async def _honour_server_pacing(self, request: CacheKey) -> None:
        operation = request.dataset
        earliest = max(self._earliest_next.get(request, 0.0), self._earliest_any)
        wait = earliest - self._monotonic()
        if wait <= 0:
            return
        if wait > self._policy.max_server_directed_delay:
            raise EspnCooldownError(operation, wait)
        await self._sleep(wait)

    def _backoff_delay(self, attempt: int) -> float:
        ceiling = min(
            self._policy.backoff_cap,
            self._policy.backoff_initial * (1 << (attempt - 1)),
        )
        half = ceiling / 2
        return half + random.uniform(0.0, half)

    def _emit_local(self, operation: str, outcome: str, document: str) -> None:
        """An answer served without asking ESPN, which is otherwise invisible:
        a dataset nothing logs looks like a dataset nothing reads."""
        self._emit(
            operation=operation,
            method="GET",
            attempt=0,
            outcome=outcome,
            latency=0.0,
            response_bytes=len(document),
        )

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
        cached: _CacheContext | None = None,
    ) -> Any:
        # A write retried after an unknown outcome can duplicate an ESPN
        # transaction, so only reads are retried.
        retry_safe = method == "GET"
        request = (
            cached.key
            if cached is not None
            else _cache_key(operation, url, params, fantasy_filter)
        )
        attempt = 0
        while True:
            attempt += 1
            # A concurrent operation can cool the client down mid-retry, and
            # continuing would keep knocking after the decision to stop.
            self._raise_if_cooling_down(operation)
            await self._honour_server_pacing(request)
            await self._budget.acquire()

            headers = self._headers(
                fantasy_filter=fantasy_filter,
                has_json_body=json_body is not None,
                if_none_match=None if cached is None else cached.etag,
            )
            try:
                async with self._concurrency:
                    started = self._monotonic()
                    response = await self._client.request(
                        method, url, params=params, json=json_body, headers=headers
                    )
                    latency = self._monotonic() - started
            except httpx.HTTPError as exc:
                latency = self._monotonic() - started
                reason = type(exc).__name__
                retrying = retry_safe and attempt < self._policy.max_attempts
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="transient" if retrying else "failed",
                    latency=latency,
                    retry_reason=reason,
                )
                if retrying:
                    await self._sleep(self._backoff_delay(attempt))
                    continue
                self._record_resistance()
                raise EspnUnavailableError(
                    operation, f"transport failure ({reason})"
                ) from exc

            status = response.status_code
            size = len(response.content)

            if cached is not None and status == httpx.codes.NOT_MODIFIED:
                self._consecutive_resistance = 0
                cached.cache.renew(cached.key)
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="not_modified",
                    latency=latency,
                    status_code=status,
                    response_bytes=size,
                    server_directed_delay=self._note_pacing(request, response),
                )
                return _NOT_MODIFIED

            if response.is_success:
                interval = self._note_pacing(request, response)
                try:
                    # A write that carries nothing back is still a write that
                    # happened; decoding an empty body would report it failed.
                    payload = response.json() if size else None
                except ValueError as exc:
                    # A maintenance page served as 200 is ESPN pushing back, so
                    # it counts toward the cooldown instead of clearing it.
                    self._emit(
                        operation=operation,
                        method=method,
                        attempt=attempt,
                        outcome="failed",
                        latency=latency,
                        status_code=status,
                        response_bytes=size,
                        retry_reason="non-JSON body",
                        server_directed_delay=interval,
                    )
                    self._record_resistance()
                    raise EspnUnavailableError(
                        operation, "ESPN returned a non-JSON body", status_code=status
                    ) from exc
                self._consecutive_resistance = 0
                if cached is not None and size:
                    cached.cache.store(
                        cached.key,
                        document=response.text,
                        etag=response.headers.get("ETag"),
                    )
                self._emit(
                    operation=operation,
                    method=method,
                    attempt=attempt,
                    outcome="ok",
                    latency=latency,
                    status_code=status,
                    response_bytes=size,
                    server_directed_delay=interval,
                )
                return payload

            server_delay = _parse_retry_after(response.headers.get("Retry-After"))
            if server_delay is not None:
                # `Retry-After` addresses the client rather than one endpoint,
                # so it holds every operation back, and it outlives this call.
                self._earliest_any = max(
                    self._earliest_any, self._monotonic() + server_delay
                )

            retryable = (
                retry_safe
                and _is_retryable(status)
                and attempt < self._policy.max_attempts
                and (
                    server_delay is None
                    or server_delay <= self._policy.max_server_directed_delay
                )
            )
            self._emit(
                operation=operation,
                method=method,
                attempt=attempt,
                outcome="transient" if retryable else "failed",
                latency=latency,
                status_code=status,
                response_bytes=size,
                retry_reason=f"status {status}",
                server_directed_delay=server_delay,
            )
            if retryable:
                # Backoff only fills a gap ESPN did not specify: a server delay
                # is already on `_earliest_any` and the next pass waits it out.
                if server_delay is None:
                    await self._sleep(self._backoff_delay(attempt))
                continue

            if _is_resistance(status):
                self._record_resistance()
            if _is_retryable(status):
                raise EspnUnavailableError(
                    operation, f"ESPN returned HTTP {status}", status_code=status
                )
            raise EspnStatusError(operation, status, _error_envelope(response))
