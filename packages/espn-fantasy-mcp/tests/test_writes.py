"""A configured value read as a permission the installation never gave, and a
write outcome read as a different one than ESPN gave."""

from collections.abc import Callable

import httpx
import pytest
from espn_fantasy import (
    BoardWriteRefusal,
    EspnCredentials,
    LineupMove,
    LineupWriteRefusal,
)
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp.writes import (
    WRITE_MODE_VARIABLE,
    BoardWrite,
    LineupWrite,
    WriteMode,
    configured_write_mode,
    submit_draft_board,
    submit_lineup,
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


ROSTER_BODY = {
    "id": 4,
    "roster": {
        "entries": [
            {
                "playerId": player_id,
                "lineupSlotId": slot,
                "status": "NORMAL",
                "injuryStatus": "NORMAL",
                "playerPoolEntry": {
                    "id": player_id,
                    "status": "ONTEAM",
                    "onTeamId": 4,
                    "lineupLocked": False,
                    "rosterLocked": False,
                    "tradeLocked": False,
                    "player": {
                        "id": player_id,
                        "fullName": f"Player {player_id}",
                        "defaultPositionId": 2,
                        "eligibleSlots": [0, 2, 20],
                        "proTeamId": 12,
                        "injured": False,
                        "stats": [],
                    },
                },
            }
            for player_id, slot in ((16800, 20), (4429205, 2))
        ]
    },
}

FILED = {"id": "bb95c842-0000-0000-0000-000000000000", "type": "ROSTER"}

BENCHED = LineupMove(player_id=4429205, from_slot_id=2, to_slot_id=20)
STARTED = LineupMove(player_id=16800, from_slot_id=20, to_slot_id=2)


def lineup_handler(write: httpx.Response) -> MockHandler:
    """The roster read every lineup change takes, and one answer to the write."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=ROSTER_BODY)
        return write

    return handler


async def set_lineup(handler: MockHandler, mode: WriteMode) -> LineupWrite:
    http = build_client(handler)
    try:
        return await submit_lineup(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            scoring_period=5,
            member_id="{SWID}",
            placements={16800: 2},
            mode=mode,
        )
    finally:
        await http.aclose()


@pytest.mark.anyio
async def test_a_disabled_installation_does_not_even_read() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    assert await set_lineup(handler, "disabled") == LineupWrite(
        outcome="not_submitted",
        moves=(),
        transaction_id=None,
        reason="disabled",
        detail=None,
    )


@pytest.mark.anyio
async def test_a_dry_run_reports_the_change_it_would_have_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            raise AssertionError("a write left the process")
        return httpx.Response(200, json=ROSTER_BODY)

    assert await set_lineup(handler, "dry_run") == LineupWrite(
        outcome="not_submitted",
        moves=(STARTED, BENCHED),
        transaction_id=None,
        reason="dry_run",
        detail=None,
    )


@pytest.mark.anyio
async def test_a_lineup_already_set_is_not_reported_as_a_change_that_was_made() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            raise AssertionError("a write left the process")
        return httpx.Response(200, json=ROSTER_BODY)

    http = build_client(handler)
    try:
        settled = await submit_lineup(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            scoring_period=5,
            member_id="{SWID}",
            placements={4429205: 2},
            mode="enabled",
        )
    finally:
        await http.aclose()

    assert settled == LineupWrite(
        outcome="not_submitted",
        moves=(),
        transaction_id=None,
        reason="already_set",
        detail=None,
    )


@pytest.mark.anyio
async def test_an_accepted_change_carries_what_espn_filed_it_under() -> None:
    accepted = await set_lineup(
        lineup_handler(httpx.Response(200, json=FILED)), "enabled"
    )

    assert accepted == LineupWrite(
        outcome="accepted",
        moves=(STARTED, BENCHED),
        transaction_id=FILED["id"],
        reason=None,
        detail=None,
    )


@pytest.mark.anyio
async def test_a_refusal_carries_espn_s_own_words_where_it_cannot_name_the_type() -> (
    None
):
    # Most conditions this write meets have no member to classify them as, so
    # a refusal reporting only `unclassified` would say nothing actionable.
    refused = await set_lineup(
        lineup_handler(
            httpx.Response(
                409,
                json={
                    "messages": ["Player is locked."],
                    "details": [{"type": "TRAN_LINEUP_LOCKED"}],
                },
            )
        ),
        "enabled",
    )

    assert refused == LineupWrite(
        outcome="refused",
        moves=(STARTED, BENCHED),
        transaction_id=None,
        reason=LineupWriteRefusal.UNCLASSIFIED,
        detail="Player is locked.",
    )


@pytest.mark.anyio
async def test_a_change_that_never_got_an_answer_is_not_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=ROSTER_BODY)
        raise httpx.ReadTimeout("gave up waiting")

    assert await set_lineup(handler, "enabled") == LineupWrite(
        outcome="unacknowledged",
        moves=(STARTED, BENCHED),
        transaction_id=None,
        reason=None,
        detail=None,
    )
