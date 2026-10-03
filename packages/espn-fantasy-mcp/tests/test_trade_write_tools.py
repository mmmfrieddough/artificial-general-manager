"""What the four trade tools would send, and what they name when they return."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from espn_fantasy_mcp.writes import WRITE_MODE_VARIABLE
from fantasy_state import read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    KANSAS_CITY,
    LEAGUE_ID,
    NFL_BODY,
    SEASON,
    SWID,
    install,
    league_body,
    named_players_body,
    rosters_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

RUNNING_BACK = 2
BENCH = 20
PERIOD = 5

OUR_TEAM_ID = 4
THEIR_TEAM_ID = 1
OURS = 400
THEIRS = 401
OFFER_ID = "7ae92f06-0000-4000-8000-000000000000"
FILED = "bb95c842-0000-0000-0000-000000000000"

LEAGUE_BODY = league_body(
    scoring_period=PERIOD, lineup_slot_counts={"0": 1, "2": 1, "20": 5}
)
ROSTERS_BODY = rosters_body(
    {OUR_TEAM_ID: {OURS: RUNNING_BACK}, THEIR_TEAM_ID: {THEIRS: BENCH}}
)
PLAYERS_BODY = named_players_body(
    {OURS: ("Owen Ours", 2, KANSAS_CITY), THEIRS: ("Theo Theirs", 3, KANSAS_CITY)}
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")


def answering(write: httpx.Response) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return write
        view = request.url.params.get("view")
        if view == "mRoster":
            return httpx.Response(200, json=ROSTERS_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        return httpx.Response(200, json=LEAGUE_BODY)

    return handler


def accepted(filed: str = FILED) -> MockHandler:
    return answering(httpx.Response(200, json={"id": filed, "status": "PENDING"}))


def call(tool: str, handler: MockHandler, **arguments: Any) -> CallToolResult:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1, burst_requests=100),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    return result


def structured(tool: str, handler: MockHandler, **arguments: Any) -> Any:
    result = call(tool, handler, **arguments)
    assert not result.is_error, result.content
    return result.structured_content


def recorded(handler: MockHandler) -> tuple[MockHandler, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return recording, seen


@pytest.mark.usefixtures("configured")
def test_the_offer_names_each_player_against_the_team_actually_holding_him() -> None:
    recording, seen = recorded(accepted(OFFER_ID))

    result = structured(
        "espn_propose_trade",
        recording,
        to_team_id=THEIR_TEAM_ID,
        you_send=[OURS],
        you_receive=[THEIRS],
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    sent = json.loads(submitted.content)
    assert submitted.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert sent["memberId"] == SWID
    assert sent["scoringPeriodId"] == PERIOD
    assert sent["items"] == [
        {
            "playerId": OURS,
            "type": "TRADE",
            "fromTeamId": OUR_TEAM_ID,
            "toTeamId": THEIR_TEAM_ID,
            "fromLineupSlotId": RUNNING_BACK,
            "toLineupSlotId": BENCH,
        },
        {
            "playerId": THEIRS,
            "type": "TRADE",
            "fromTeamId": THEIR_TEAM_ID,
            "toTeamId": OUR_TEAM_ID,
            "fromLineupSlotId": BENCH,
            "toLineupSlotId": BENCH,
        },
    ]
    assert result == {
        "outcome": "accepted",
        "offer": [
            {
                "player_id": OURS,
                "name": "Owen Ours",
                "position": "RB",
                "pro_team": "KC",
                "from_team_id": OUR_TEAM_ID,
                "to_team_id": THEIR_TEAM_ID,
            },
            {
                "player_id": THEIRS,
                "name": "Theo Theirs",
                "position": "WR",
                "pro_team": "KC",
                "from_team_id": THEIR_TEAM_ID,
                "to_team_id": OUR_TEAM_ID,
            },
        ],
        "transaction_id": OFFER_ID,
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_offering_a_player_the_other_team_holds_is_refused_before_anything_is_sent() -> (
    None
):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match=f"team {OUR_TEAM_ID} is not holding"):
        call(
            "espn_propose_trade",
            handler,
            to_team_id=THEIR_TEAM_ID,
            you_send=[THEIRS],
        )


@pytest.mark.parametrize(
    ("tool", "stage", "run"),
    [
        ("espn_accept_trade", "TRADE_ACCEPT", "EXECUTE"),
        ("espn_reject_trade", "TRADE_DECLINE", "EXECUTE"),
        ("espn_cancel_trade", "TRADE_PROPOSAL", "CANCEL"),
    ],
)
@pytest.mark.usefixtures("configured")
def test_each_answer_names_the_offer_and_sends_its_own_stage(
    tool: str, stage: str, run: str
) -> None:
    recording, seen = recorded(accepted())

    result = structured(tool, recording, transaction_id=OFFER_ID)

    (submitted,) = [request for request in seen if request.method == "POST"]
    sent = json.loads(submitted.content)
    assert (sent["type"], sent["executionType"]) == (stage, run)
    assert sent["relatedTransactionId"] == OFFER_ID
    assert result == {
        "outcome": "accepted",
        "offer": [],
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.parametrize(
    "tool",
    [
        "espn_propose_trade",
        "espn_accept_trade",
        "espn_reject_trade",
        "espn_cancel_trade",
    ],
)
def test_a_write_this_installation_never_permitted_is_not_reported_as_one_made(
    tool: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    arguments: dict[str, Any] = (
        {"to_team_id": THEIR_TEAM_ID, "you_send": [OURS]}
        if tool == "espn_propose_trade"
        else {"transaction_id": OFFER_ID}
    )
    result = structured(tool, handler, **arguments)

    assert result == {
        "outcome": "not_submitted",
        "offer": [],
        "transaction_id": None,
        "reason": "disabled",
        "detail": None,
    }
