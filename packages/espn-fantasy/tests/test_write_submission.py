"""Write outcomes a caller would act on wrongly if they were reported alike."""

import json
from typing import Any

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
# The writes host answers a GET with `405`, so a read needs the reads host.
TEAM_READ_URL = (
    "https://lm-api-reads.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/1612301858/teams/1"
)

BOARD = {"draftStrategy": {"draftList": [{"playerId": 16800}, {"playerId": 4429202}]}}

# ESPN answers a team write with the whole team object.
STORED_BOARD = {
    "abbrev": "PPT",
    "draftStrategy": {
        "draftList": [
            {"auctionValue": 0, "playerId": 16800},
            {"auctionValue": 0, "playerId": 4429202},
        ]
    },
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

# ESPN's malformed-payload refusal really does arrive with no `details` array.
INVALID_INPUT = {"messages": ["Invalid Input."]}


async def test_an_accepted_write_sends_the_payload_and_returns_the_answer() -> None:
    submitted: list[object] = []

    def handler(request: httpx.Request) -> httpx.Response:
        submitted.append(json.loads(request.content))
        return httpx.Response(200, json=STORED_BOARD)

    client = build_client(handler, clock=FakeClock())
    result = await submit_write(
        client, operation="draft_board", url=TEAM_URL, payload=BOARD
    )
    await client.aclose()

    assert submitted == [BOARD]
    assert result == WriteAccepted(payload=STORED_BOARD)


@pytest.mark.parametrize(
    ("status", "envelope", "expected"),
    [
        pytest.param(
            409,
            DRAFT_ALREADY_COMPLETE,
            WriteRejected(
                status_code=409,
                reason="DRAFT_ALREADY_COMPLETE",
                message="Draft is already in complete.",
            ),
            id="typed",
        ),
        pytest.param(
            400,
            INVALID_INPUT,
            WriteRejected(status_code=400, reason=None, message="Invalid Input."),
            id="no details array",
        ),
    ],
)
async def test_a_refusal_is_read_from_the_envelope_and_never_carries_a_body(
    status: int, envelope: Any, expected: WriteRejected
) -> None:
    client = build_client(
        lambda request: httpx.Response(status, json=envelope), clock=FakeClock()
    )
    result = await submit_write(
        client, operation="draft_board", url=TEAM_URL, payload=BOARD
    )
    await client.aclose()

    assert result == expected


async def test_an_answer_that_never_arrived_is_unknown_rather_than_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("gave up waiting", request=request)

    client = build_client(handler, clock=FakeClock())
    result = await submit_write(
        client, operation="draft_board", url=TEAM_URL, payload=BOARD
    )
    await client.aclose()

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
        client, operation="draft_board", url=TEAM_URL, payload=BOARD
    )
    await client.aclose()

    assert isinstance(result, WriteNotSubmitted)
    assert attempts == 1
