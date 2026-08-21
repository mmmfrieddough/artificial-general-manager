"""A configured value read as a permission the installation never gave, and a
write outcome read as a different one than ESPN gave."""

from collections.abc import Callable

import httpx
import pytest
from espn_fantasy import BoardWriteRefusal, EspnCredentials
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp.writes import (
    WRITE_MODE_VARIABLE,
    BoardWrite,
    WriteMode,
    configured_write_mode,
    submit_draft_board,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ("disabled", "disabled"),
        ("dry-run", "dry_run"),
        ("enabled", "enabled"),
        ("dry_run", "disabled"),
        ("Enabled", "disabled"),
    ],
)
def test_only_a_named_mode_is_recognized(
    monkeypatch: pytest.MonkeyPatch, configured: str, expected: WriteMode
) -> None:
    monkeypatch.setenv(WRITE_MODE_VARIABLE, configured)

    assert configured_write_mode() == expected


def test_an_undeclared_variable_is_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    assert configured_write_mode() == "disabled"


def build_client(
    handler: MockHandler, policy: TransportPolicy | None = None
) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="SYNTHETIC"),
        policy=policy if policy is not None else TransportPolicy(),
        transport=httpx.MockTransport(handler),
        telemetry=lambda record: None,
    )


async def submit(handler: MockHandler, mode: WriteMode) -> BoardWrite:
    http = build_client(handler)
    try:
        return await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800, 4429205],
            mode=mode,
        )
    finally:
        await http.aclose()


def refuse(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        409,
        json={
            "messages": ["Draft is already in progress."],
            "details": [{"message": "…", "type": "DRAFT_ALREADY_INPROGRESS"}],
        },
    )


@pytest.mark.parametrize("mode", ["disabled", "dry_run"])
@pytest.mark.anyio
async def test_a_mode_short_of_enabled_sends_nothing(mode: WriteMode) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a write left the process")

    result = await submit(handler, mode)

    assert result == BoardWrite(outcome="not_submitted", board=None, reason=mode)


@pytest.mark.anyio
async def test_an_accepted_write_carries_the_board_espn_stored() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": 4,
                "draftStrategy": {
                    "draftList": [{"playerId": 16800}, {"playerId": 4429205}]
                },
            },
        )

    assert await submit(handler, "enabled") == BoardWrite(
        outcome="accepted", board=(16800, 4429205), reason=None
    )


@pytest.mark.anyio
async def test_a_refusal_names_the_condition_and_reports_no_board() -> None:
    assert await submit(refuse, "enabled") == BoardWrite(
        outcome="refused", board=None, reason=BoardWriteRefusal.DRAFT_IN_PROGRESS
    )


@pytest.mark.anyio
async def test_a_write_that_never_got_an_answer_is_not_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("gave up waiting")

    assert await submit(handler, "enabled") == BoardWrite(
        outcome="unacknowledged", board=None, reason=None
    )


@pytest.mark.anyio
async def test_a_write_the_adapter_held_back_is_the_one_a_resend_is_safe_for() -> None:
    http = build_client(
        lambda request: httpx.Response(503),
        TransportPolicy(max_attempts=1, cooldown_after_failures=1),
    )
    try:
        await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800],
            mode="enabled",
        )
        held_back = await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800],
            mode="enabled",
        )
    finally:
        await http.aclose()

    assert held_back == BoardWrite(
        outcome="not_submitted", board=None, reason="cooling_down"
    )
