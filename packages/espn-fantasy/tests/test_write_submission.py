"""Write outcomes a caller would act on wrongly if they were reported alike."""

import json

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import (
    WriteAccepted,
    WriteNotSubmitted,
    WriteRejected,
    WriteUnknown,
    submit_write,
)
from espn_fantasy.transport import EspnUnavailableError, TransportPolicy

pytestmark = pytest.mark.anyio

TEAM_URL = (
    "https://lm-api-writes.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/1612301858/teams/1"
)
# A GET to the writes host is answered `405`, so a read is a separate request to
# a separate host and cannot reuse the write's address.
TEAM_READ_URL = (
    "https://lm-api-reads.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/1612301858/teams/1"
)

STORED_BOARD = {
    "abbrev": "PPT",
    "draftStrategy": {"draftList": [{"auctionValue": 0, "playerId": 16800}]},
    "id": 1,
}

DRAFT_ALREADY_COMPLETE = {
    "messages": ["Draft is already in complete."],
    "details": [
        {
            "message": "Draft is already in complete.",
            "shortMessage": "Draft is already in complete.",
            "resolution": None,
            "type": "DRAFT_ALREADY_COMPLETE",
            "metaData": None,
        }
    ],
}

# The envelope with no `details` at all, which is the malformed-payload refusal
# and the one a hand-written fixture is likeliest to omit.
INVALID_INPUT = {"messages": ["Invalid Input."]}


async def test_the_payload_is_built_from_state_reloaded_before_the_write() -> None:
    calls: list[str] = []
    submitted: list[object] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("write")
        submitted.append(json.loads(request.content))
        return httpx.Response(200, json=STORED_BOARD)

    async def reload() -> list[int]:
        calls.append("reload")
        return [16800, 4429202]

    client = build_client(handler, clock=FakeClock())
    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=reload,
        build_payload=lambda stored: {
            "draftStrategy": {"draftList": [{"playerId": player} for player in stored]}
        },
    )
    await client.aclose()

    assert calls == ["reload", "write"]
    assert submitted == [
        {"draftStrategy": {"draftList": [{"playerId": 16800}, {"playerId": 4429202}]}}
    ]
    assert result == WriteAccepted(payload=STORED_BOARD)


async def test_a_typed_refusal_carries_its_type_and_never_a_body() -> None:
    client = build_client(
        lambda request: httpx.Response(409, json=DRAFT_ALREADY_COMPLETE),
        clock=FakeClock(),
    )
    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=_no_state,
        build_payload=lambda _: {"draftStrategy": {"draftList": []}},
    )
    await client.aclose()

    assert result == WriteRejected(
        status_code=409,
        reason="DRAFT_ALREADY_COMPLETE",
        message="Draft is already in complete.",
    )


async def test_a_refusal_without_details_keeps_its_message_and_status() -> None:
    client = build_client(
        lambda request: httpx.Response(400, json=INVALID_INPUT), clock=FakeClock()
    )
    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=_no_state,
        build_payload=lambda _: {"draftStrategy": {"draftList": "not a list"}},
    )
    await client.aclose()

    assert result == WriteRejected(
        status_code=400, reason=None, message="Invalid Input."
    )


async def test_an_answer_that_never_arrived_is_unknown_rather_than_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("gave up waiting", request=request)

    client = build_client(handler, clock=FakeClock())
    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=_no_state,
        build_payload=lambda _: {"draftStrategy": {"draftList": []}},
    )
    await client.aclose()

    # Abandoning the request has been observed not to stop ESPN committing it.
    assert isinstance(result, WriteUnknown)


async def test_a_write_the_adapter_held_back_is_not_submitted() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429)

    client = build_client(
        handler,
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1, cooldown_after_failures=1),
    )
    with pytest.raises(EspnUnavailableError):
        await client.get_json(operation="draft_board_read", url=TEAM_READ_URL)

    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=_no_state,
        build_payload=lambda _: {"draftStrategy": {"draftList": []}},
    )
    await client.aclose()

    assert isinstance(result, WriteNotSubmitted)
    assert attempts == 1


async def test_a_reload_that_fails_submits_nothing() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, json=STORED_BOARD)

    async def reload() -> None:
        raise EspnUnavailableError("draft_board_read", "unusable body: 'teams'")

    client = build_client(handler, clock=FakeClock())
    result = await submit_write(
        client,
        operation="draft_board",
        url=TEAM_URL,
        reload=reload,
        build_payload=lambda _: {"draftStrategy": {"draftList": []}},
    )
    await client.aclose()

    assert isinstance(result, WriteNotSubmitted)
    assert attempts == 0


async def _no_state() -> None:
    return None
