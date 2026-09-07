"""What the lineup write tool would send, and what it names when it comes back."""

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
    LEAGUE_ID,
    NFL_BODY,
    SEASON,
    SWID,
    TEAM_ID,
    install,
    league_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

QUARTERBACK = 0
RUNNING_BACK = 2
BENCH = 20
INJURED_RESERVE = 21
PERIOD = 5

LEAGUE_BODY = league_body(
    scoring_period=PERIOD, lineup_slot_counts={"0": 1, "2": 1, "20": 5, "21": 1}
)

STARTING_BACK = 400
BENCHED_BACK = 401
RESERVED_BACK = 402
FILED = "bb95c842-0000-0000-0000-000000000000"


def entry(player_id: int, slot: int) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "lineupSlotId": slot,
        "status": "NORMAL",
        "injuryStatus": "NORMAL",
        "playerPoolEntry": {
            "id": player_id,
            "status": "ONTEAM",
            "onTeamId": TEAM_ID,
            "lineupLocked": False,
            "rosterLocked": False,
            "tradeLocked": False,
            "player": {
                "id": player_id,
                "fullName": f"Player {player_id}",
                "defaultPositionId": 2,
                "eligibleSlots": [QUARTERBACK, RUNNING_BACK, BENCH],
                "proTeamId": 12,
                "injured": False,
                "stats": [],
            },
        },
    }


ROSTER_BODY = {
    "id": TEAM_ID,
    "roster": {
        "entries": [
            entry(STARTING_BACK, RUNNING_BACK),
            entry(BENCHED_BACK, BENCH),
            entry(RESERVED_BACK, INJURED_RESERVE),
        ]
    },
}


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")


def answering(write: httpx.Response) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return write
        view = request.url.params.get("view")
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "mRoster":
            return httpx.Response(200, json=ROSTER_BODY)
        return httpx.Response(200, json=LEAGUE_BODY)

    return handler


def accepted() -> MockHandler:
    return answering(httpx.Response(200, json={"id": FILED, "type": "ROSTER"}))


def call(handler: MockHandler, **arguments: Any) -> CallToolResult:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, "espn_set_lineup", arguments)
    assert isinstance(result, CallToolResult)
    return result


def structured(handler: MockHandler, **arguments: Any) -> Any:
    result = call(handler, **arguments)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_agent_names_slots_rather_than_the_ids_espn_numbers_them_by() -> None:
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    result = structured(
        recording, placements=[{"slot": "RB", "player_id": BENCHED_BACK}]
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert submitted.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert result == {
        "outcome": "accepted",
        "moves": [
            {"player_id": STARTING_BACK, "from_slot": "RB", "to_slot": "Bench"},
            {"player_id": BENCHED_BACK, "from_slot": "Bench", "to_slot": "RB"},
        ],
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_slot_this_league_does_not_field_is_refused_before_anything_is_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="starts no TE"):
        call(handler, placements=[{"slot": "TE", "player_id": BENCHED_BACK}])


@pytest.mark.usefixtures("configured")
def test_a_player_named_twice_is_refused_rather_than_resolved_to_one_slot() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="placed twice"):
        call(
            handler,
            placements=[
                {"slot": "RB", "player_id": BENCHED_BACK},
                {"slot": "QB", "player_id": BENCHED_BACK},
            ],
        )


@pytest.mark.usefixtures("configured")
def test_an_empty_lineup_is_refused_rather_than_benching_the_whole_team() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    with pytest.raises(ToolError):
        call(handler, placements=[])


@pytest.mark.usefixtures("configured")
def test_a_reserved_player_is_not_placed_by_a_lineup_change() -> None:
    # Activating one is a roster move ESPN gates on its own rules, so a lineup
    # that appeared to do it would report a change it never made.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="injured reserve"):
        call(handler, placements=[{"slot": "RB", "player_id": RESERVED_BACK}])


def test_a_write_this_installation_never_permitted_is_not_reported_as_one_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    result = structured(handler, placements=[{"slot": "RB", "player_id": BENCHED_BACK}])

    assert result == {
        "outcome": "not_submitted",
        "moves": [],
        "transaction_id": None,
        "reason": "disabled",
        "detail": None,
    }


def test_the_member_espn_files_the_change_under_is_the_installed_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    structured(recording, placements=[{"slot": "RB", "player_id": BENCHED_BACK}])

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert json.loads(submitted.content)["memberId"] == SWID
