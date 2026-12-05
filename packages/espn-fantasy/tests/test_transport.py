"""Transport behaviour whose failure ESPN would report and the project would not."""

import dataclasses

import anyio
import anyio.lowlevel
import httpx
import pytest
from conftest import ESPN_S2, SWID, FakeClock, build_client
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import (
    CURRENT_PROFILE,
    EspnCooldownError,
    EspnStatusError,
    EspnUnavailableError,
    RequestTelemetry,
    TransportPolicy,
)

pytestmark = pytest.mark.anyio

LEAGUE_URL = (
    "https://lm-api-reads.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/9998887"
)
# Everything httpx itself puts on the wire, so the assertion below can be an
# allowlist: any other header fails the test.
TRANSPORT_OWNED_HEADERS = frozenset({"host", "accept-encoding", "connection"})


def json_ok(
    payload: object = None, headers: dict[str, str] | None = None
) -> httpx.Response:
    return httpx.Response(
        200, json=payload if payload is not None else {"ok": True}, headers=headers
    )


async def test_sends_the_profile_and_nothing_a_browser_would_have_added() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok()

    client = build_client(handler, clock=FakeClock())
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    headers = seen[0].headers
    assert headers["accept"] == "application/json"
    assert headers["x-fantasy-source"] == "kona"
    assert headers["x-fantasy-platform"] == "espn-fantasy-web"
    assert headers["user-agent"].startswith("python-httpx/")
    assert headers["cookie"] == f"SWID={SWID}; espn_s2={ESPN_S2}"

    assert set(headers.keys()) - TRANSPORT_OWNED_HEADERS == {
        "accept",
        "user-agent",
        "x-fantasy-source",
        "x-fantasy-platform",
        "cookie",
    }


async def test_sends_the_filter_and_content_type_only_when_the_operation_needs_them() -> (
    None
):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok()

    client = build_client(handler, clock=FakeClock())
    await client.get_json(
        operation="league_players", url=LEAGUE_URL, fantasy_filter='{"players":{}}'
    )
    await client.post_json(
        operation="set_lineup", url=LEAGUE_URL, json_body={"items": []}
    )
    await client.aclose()

    assert seen[0].headers["x-fantasy-filter"] == '{"players":{}}'
    assert "content-type" not in seen[0].headers
    assert seen[1].headers["content-type"] == "application/json"
    assert "x-fantasy-filter" not in seen[1].headers


async def test_a_cookie_espn_sets_is_never_sent_back() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok(headers={"Set-Cookie": "ESPN_TRACKING=abc123; Path=/"})

    client = build_client(handler, clock=FakeClock())
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert seen[1].headers["cookie"] == f"SWID={SWID}; espn_s2={ESPN_S2}"


async def test_a_client_without_credentials_sends_no_cookie() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_ok(headers={"Set-Cookie": "ESPN_TRACKING=abc123; Path=/"})

    client = build_client(handler, clock=FakeClock(), credentials=None)
    await client.get_json(operation="league_template", url=LEAGUE_URL)
    await client.get_json(operation="league_template", url=LEAGUE_URL)
    await client.aclose()

    assert all("cookie" not in request.headers for request in seen)


async def test_a_read_retries_a_transient_status_and_backs_off() -> None:
    statuses = [503, 200]

    def handler(request: httpx.Request) -> httpx.Response:
        status = statuses.pop(0)
        return json_ok() if status == 200 else httpx.Response(status)

    clock = FakeClock()
    client = build_client(handler, clock=clock)
    answer = await client.get_json(operation="league_settings", url=LEAGUE_URL)
    assert answer.payload == {"ok": True}
    await client.aclose()

    assert not statuses
    policy = TransportPolicy()
    assert len(clock.slept) == 1
    assert policy.backoff_initial / 2 <= clock.slept[0] <= policy.backoff_initial


async def test_a_read_gives_up_at_the_attempt_cap() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    policy = TransportPolicy(max_attempts=3, cooldown_after_failures=3)
    client = build_client(handler, clock=FakeClock(), policy=policy)
    with pytest.raises(EspnUnavailableError) as caught:
        await client.get_json(operation="league_settings", url=LEAGUE_URL)

    assert attempts == 3
    assert caught.value.status_code == 503

    # Three exhausted attempts are one failed operation, not three: the next
    # call still reaches ESPN rather than meeting a five-minute cooldown.
    with pytest.raises(EspnUnavailableError):
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert attempts == 6


async def test_a_write_is_never_retried() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    client = build_client(handler, clock=FakeClock())
    with pytest.raises(EspnUnavailableError):
        await client.post_json(
            operation="set_lineup", url=LEAGUE_URL, json_body={"items": []}
        )
    await client.aclose()

    assert attempts == 1


async def test_forbidden_is_surfaced_unretried_and_uninterpreted() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(403)

    client = build_client(handler, clock=FakeClock())
    with pytest.raises(EspnStatusError) as caught:
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert attempts == 1
    assert caught.value.status_code == 403
    assert "credential" not in str(caught.value).lower()


async def test_a_refusal_carries_its_envelope_without_putting_it_in_the_message() -> (
    None
):
    envelope = {
        "messages": ["Draft is already in complete."],
        "details": [{"type": "DRAFT_ALREADY_COMPLETE"}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json=envelope)

    client = build_client(handler, clock=FakeClock())
    with pytest.raises(EspnStatusError) as caught:
        await client.post_json(
            operation="draft_board", url=LEAGUE_URL, json_body={"draftStrategy": {}}
        )
    await client.aclose()

    assert caught.value.error is not None
    assert caught.value.error.error_type == "DRAFT_ALREADY_COMPLETE"
    assert caught.value.error.messages == ("Draft is already in complete.",)
    assert "Draft is already in complete." not in str(caught.value)


async def test_a_refusal_espn_did_not_send_json_for_still_raises_its_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="<html>no</html>")

    client = build_client(handler, clock=FakeClock())
    with pytest.raises(EspnStatusError) as caught:
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert caught.value.status_code == 400
    assert caught.value.error is None


async def test_repeated_resistance_stops_the_adapter_asking() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429)

    policy = TransportPolicy(
        max_attempts=1, cooldown_after_failures=2, cooldown_duration=300.0
    )
    clock = FakeClock()
    client = build_client(handler, clock=clock, policy=policy)

    for _ in range(2):
        with pytest.raises(EspnUnavailableError):
            await client.get_json(operation="league_settings", url=LEAGUE_URL)

    with pytest.raises(EspnCooldownError) as caught:
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    assert attempts == 2
    assert caught.value.retry_after == pytest.approx(300.0)

    clock.now += 301.0
    with pytest.raises(EspnUnavailableError):
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()
    assert attempts == 3


async def test_retry_after_replaces_the_computed_backoff() -> None:
    statuses = [429, 200]

    def handler(request: httpx.Request) -> httpx.Response:
        status = statuses.pop(0)
        return (
            json_ok()
            if status == 200
            else httpx.Response(429, headers={"Retry-After": "7"})
        )

    clock = FakeClock()
    client = build_client(handler, clock=clock)
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert clock.slept == [7.0]


async def test_a_retry_after_beyond_the_cap_ends_the_call_rather_than_probing() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, headers={"Retry-After": "600"})

    clock = FakeClock()
    client = build_client(handler, clock=clock)
    with pytest.raises(EspnUnavailableError):
        await client.get_json(operation="league_settings", url=LEAGUE_URL)

    assert attempts == 1
    assert clock.slept == []

    # The directive outlives the call that received it.
    with pytest.raises(EspnCooldownError) as caught:
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert attempts == 1
    assert caught.value.retry_after == pytest.approx(600.0)


async def test_a_polling_interval_paces_that_request_and_is_never_invented() -> None:
    def paced(request: httpx.Request) -> httpx.Response:
        return json_ok(headers={"Polling-Interval": "30"})

    clock = FakeClock()
    client = build_client(paced, clock=clock)
    await client.get_json(operation="recent_activity", url=LEAGUE_URL)
    await client.get_json(operation="recent_activity", url=LEAGUE_URL)
    await client.aclose()
    assert clock.slept == [30.0]

    silent_clock = FakeClock()
    silent = build_client(lambda request: json_ok(), clock=silent_clock)
    await silent.get_json(operation="recent_activity", url=LEAGUE_URL)
    await silent.get_json(operation="recent_activity", url=LEAGUE_URL)
    await silent.aclose()
    assert silent_clock.slept == []


async def test_a_polling_interval_paces_a_repeat_and_not_the_next_page() -> None:
    def paced(request: httpx.Request) -> httpx.Response:
        return json_ok(headers={"Polling-Interval": "10"})

    clock = FakeClock()
    client = build_client(paced, clock=clock)
    for offset in (0, 25, 50):
        await client.get_json(
            operation="activity",
            url=LEAGUE_URL,
            fantasy_filter=f'{{"offset": {offset}}}',
        )
    assert clock.slept == []

    await client.get_json(
        operation="activity", url=LEAGUE_URL, fantasy_filter='{"offset": 0}'
    )
    await client.aclose()
    assert clock.slept == [10.0]


async def test_a_polling_interval_past_the_cap_is_honoured_not_shortened() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_ok(headers={"Polling-Interval": "300"})

    clock = FakeClock()
    client = build_client(handler, clock=clock)
    await client.get_json(operation="recent_activity", url=LEAGUE_URL)

    with pytest.raises(EspnCooldownError) as caught:
        await client.get_json(operation="recent_activity", url=LEAGUE_URL)
    await client.aclose()

    assert calls == 1
    assert clock.slept == []
    assert caught.value.retry_after == pytest.approx(300.0)


async def test_a_write_answered_with_no_content_is_a_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    client = build_client(handler, clock=FakeClock())
    assert (
        await client.post_json(
            operation="set_lineup", url=LEAGUE_URL, json_body={"items": []}
        )
        is None
    )
    await client.aclose()


async def test_telemetry_carries_no_credential_and_no_url() -> None:
    records: list[RequestTelemetry] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return json_ok()

    client = build_client(handler, clock=FakeClock(), telemetry=records.append)
    await client.get_json(
        operation="league_players",
        url=LEAGUE_URL,
        params={"view": "kona_player_info"},
        fantasy_filter='{"players":{"limit":50}}',
    )
    await client.aclose()

    assert [record.outcome for record in records] == ["ok"]
    emitted = " ".join(str(value) for value in dataclasses.asdict(records[0]).values())
    for secret in (SWID, ESPN_S2, LEAGUE_URL, "9998887", "kona_player_info"):
        assert secret not in emitted
    assert records[0].operation == "league_players"
    assert records[0].status_code == 200
    assert records[0].profile_version == CURRENT_PROFILE.version


async def test_credentials_do_not_print_themselves() -> None:
    credentials = EspnCredentials(swid=SWID, espn_s2=ESPN_S2)
    for rendered in (repr(credentials), repr([credentials]), f"{credentials!r}"):
        assert ESPN_S2 not in rendered
        assert SWID not in rendered


async def test_concurrency_stays_within_the_policy() -> None:
    in_flight = 0
    peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await anyio.lowlevel.checkpoint()
        in_flight -= 1
        return json_ok()

    policy = TransportPolicy(max_concurrency=2, burst_requests=6)
    client = build_client(handler, clock=FakeClock(), policy=policy)
    async with anyio.create_task_group() as tasks:
        for _ in range(6):
            tasks.start_soon(
                lambda: client.get_json(operation="league_settings", url=LEAGUE_URL)
            )
    await client.aclose()

    assert peak <= 2


async def test_the_budget_keeps_moving_when_the_wait_it_computes_rounds_away() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_ok()

    clock = FakeClock()
    # Pinned because the readings below only leave the bucket a rounding error
    # short of a whole token at this rate and burst, which is where the wait to
    # fill it is finer than the reading it is added to.
    policy = TransportPolicy(sustained_requests_per_minute=30.0, burst_requests=5)
    client = build_client(handler, clock=clock, policy=policy)
    for _ in range(4):
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    clock.now = 0.001
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    clock.now = 0.002
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert calls == 6


async def test_a_maintenance_page_served_as_success_still_counts_as_resistance() -> (
    None
):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, text="<html>maintenance</html>")

    policy = TransportPolicy(cooldown_after_failures=2)
    client = build_client(handler, clock=FakeClock(), policy=policy)
    for _ in range(2):
        with pytest.raises(EspnUnavailableError) as caught:
            await client.get_json(operation="league_settings", url=LEAGUE_URL)
        assert str(caught.value) == "league_settings: ESPN returned a non-JSON body"

    with pytest.raises(EspnCooldownError):
        await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()

    assert calls == 2
