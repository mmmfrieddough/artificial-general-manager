"""What the lineup writes would send, and what they name when they come back."""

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
    roster_body,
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

STARTER = {"slot": "QB", "player_id": None}
"""The other seat this league fields, left empty where a test is not about it."""

STARTING_BACK = 400
BENCHED_BACK = 401
RESERVED_BACK = 402
FILED = "bb95c842-0000-0000-0000-000000000000"

UNNAMED = 22
"""A slot ESPN defines and `LINEUP_SLOT_NAMES` does not name."""


ROSTER_BODY = roster_body(
    {
        STARTING_BACK: RUNNING_BACK,
        BENCHED_BACK: BENCH,
        RESERVED_BACK: INJURED_RESERVE,
    }
)

PLAYERS_BODY = named_players_body(
    {
        STARTING_BACK: ("Sol Starter", 2, KANSAS_CITY),
        BENCHED_BACK: ("Ben Benched", 2, KANSAS_CITY),
        RESERVED_BACK: ("Rex Reserved", 2, KANSAS_CITY),
    }
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")


def answering(
    write: httpx.Response, league: dict[str, Any] = LEAGUE_BODY
) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return write
        view = request.url.params.get("view")
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "mRoster":
            return httpx.Response(200, json=ROSTER_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        return httpx.Response(200, json=league)

    return handler


def accepted() -> MockHandler:
    return answering(httpx.Response(200, json={"id": FILED, "type": "ROSTER"}))


def invoke(
    tool: str, handler: MockHandler, arguments: dict[str, Any]
) -> CallToolResult:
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


def call(handler: MockHandler, **arguments: Any) -> CallToolResult:
    return invoke("espn_set_lineup", handler, arguments)


def move(handler: MockHandler, *moves: dict[str, Any]) -> CallToolResult:
    return invoke("espn_move_players", handler, {"moves": list(moves)})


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
        recording, placements=[STARTER, {"slot": "RB", "player_id": BENCHED_BACK}]
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert submitted.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert result == {
        "outcome": "accepted",
        "moves": [
            {
                "player_id": STARTING_BACK,
                "name": "Sol Starter",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "RB",
                "to_slot": "Bench",
            },
            {
                "player_id": BENCHED_BACK,
                "name": "Ben Benched",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "Bench",
                "to_slot": "RB",
            },
        ],
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_change_espn_took_is_reported_taken_when_its_players_cannot_be_named() -> (
    None
):
    # The names are read after the write has gone, and an error there would
    # read as a write that failed, which the agent answers by sending it again.
    write = accepted()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("view") == "kona_player_info":
            return httpx.Response(500)
        return write(request)

    result = structured(
        handler, placements=[STARTER, {"slot": "RB", "player_id": BENCHED_BACK}]
    )

    assert (result["outcome"], result["transaction_id"]) == ("accepted", FILED)
    assert [(move["player_id"], move["name"]) for move in result["moves"]] == [
        (STARTING_BACK, None),
        (BENCHED_BACK, None),
    ]


@pytest.mark.usefixtures("configured")
def test_a_slot_this_league_does_not_field_is_refused_before_anything_is_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="starts no TE"):
        call(handler, placements=[STARTER, {"slot": "TE", "player_id": BENCHED_BACK}])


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
def test_a_lineup_short_of_a_seat_is_refused_rather_than_benching_who_it_forgot() -> (
    None
):
    # Everyone rostered and unplaced is benched, so a lineup naming one seat of
    # two would bench the other seat's starter without saying so.
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="names every starting seat once"):
        call(handler, placements=[{"slot": "RB", "player_id": BENCHED_BACK}])

    with pytest.raises(ToolError, match="names every starting seat once"):
        call(handler, placements=[])


@pytest.mark.usefixtures("configured")
def test_a_seat_named_twice_is_refused_where_the_league_fields_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="names every starting seat once"):
        call(
            handler,
            placements=[
                {"slot": "RB", "player_id": BENCHED_BACK},
                {"slot": "RB", "player_id": STARTING_BACK},
            ],
        )


@pytest.mark.usefixtures("configured")
def test_a_seat_left_empty_on_purpose_is_a_lineup_rather_than_a_gap() -> None:
    # The platform accepts an empty seat, and a bye can leave nobody eligible
    # for one, so refusing this would refuse a legal lineup.
    result = structured(
        accepted(),
        placements=[STARTER, {"slot": "RB", "player_id": None}],
    )

    assert result["outcome"] == "accepted"
    assert [
        (move["player_id"], move["from_slot"], move["to_slot"])
        for move in result["moves"]
    ] == [(STARTING_BACK, "RB", "Bench")]


@pytest.mark.usefixtures("configured")
def test_a_reserved_player_is_not_placed_by_a_lineup_change() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="injured reserve"):
        call(handler, placements=[STARTER, {"slot": "RB", "player_id": RESERVED_BACK}])


def test_a_write_this_installation_never_permitted_is_not_reported_as_one_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    result = structured(
        handler, placements=[STARTER, {"slot": "RB", "player_id": BENCHED_BACK}]
    )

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

    structured(
        recording, placements=[STARTER, {"slot": "RB", "player_id": BENCHED_BACK}]
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert json.loads(submitted.content)["memberId"] == SWID


@pytest.mark.usefixtures("configured")
def test_a_swap_through_injured_reserve_goes_as_one_transaction() -> None:
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    result = move(
        recording,
        {"player_id": BENCHED_BACK, "slot": "IR"},
        {"player_id": RESERVED_BACK, "slot": "Bench"},
    )

    assert not result.is_error, result.content
    (submitted,) = [request for request in seen if request.method == "POST"]
    assert [
        (item["playerId"], item["fromLineupSlotId"], item["toLineupSlotId"])
        for item in json.loads(submitted.content)["items"]
    ] == [
        (BENCHED_BACK, BENCH, INJURED_RESERVE),
        (RESERVED_BACK, INJURED_RESERVE, BENCH),
    ]
    assert result.structured_content == {
        "outcome": "accepted",
        "moves": [
            {
                "player_id": BENCHED_BACK,
                "name": "Ben Benched",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "Bench",
                "to_slot": "IR",
            },
            {
                "player_id": RESERVED_BACK,
                "name": "Rex Reserved",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "IR",
                "to_slot": "Bench",
            },
        ],
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_move_to_a_slot_the_league_does_not_field_is_refused_before_sending() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="fields no TE"):
        move(handler, {"player_id": BENCHED_BACK, "slot": "TE"})


@pytest.mark.usefixtures("configured")
def test_a_player_sent_to_two_slots_is_refused_rather_than_resolved_to_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="moved twice"):
        move(
            handler,
            {"player_id": BENCHED_BACK, "slot": "IR"},
            {"player_id": BENCHED_BACK, "slot": "RB"},
        )


@pytest.mark.usefixtures("configured")
def test_a_slot_with_no_name_is_reached_by_the_spelling_the_roster_shows() -> None:
    seen: list[httpx.Request] = []
    write = answering(
        httpx.Response(200, json={"id": FILED, "type": "ROSTER"}),
        league=league_body(
            scoring_period=PERIOD,
            lineup_slot_counts={"0": 1, "2": 1, "20": 5, "21": 1, str(UNNAMED): 1},
        ),
    )

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    result = move(recording, {"player_id": BENCHED_BACK, "slot": f"slot {UNNAMED}"})

    assert not result.is_error, result.content
    (submitted,) = [request for request in seen if request.method == "POST"]
    assert [
        item["toLineupSlotId"] for item in json.loads(submitted.content)["items"]
    ] == [UNNAMED]
