"""What the draft tools would report to the agent that ESPN did not say."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from espn_fantasy_mcp.writes import WRITE_MODE_VARIABLE
from fantasy_state import PROFILE_PATH_VARIABLE, read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    DETROIT,
    KANSAS_CITY,
    LEAGUE_ID,
    NFL_BODY,
    SEASON,
    TEAM_ID,
    install,
    league_body,
    named_players_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

UNDECODED_SLOT = 22
"""A slot ESPN defines and `LINEUP_SLOT_NAMES` does not name."""

LEAGUE_BODY = league_body(scoring_period=1, lineup_slot_counts={"0": 1, "20": 5})

PLAYERS_BODY = named_players_body(
    {
        4429795: ("Gale Gibbs", 2, DETROIT),
        3139477: ("Quinn Passer", 1, KANSAS_CITY),
        4429798: ("Tyler Tightend", 4, DETROIT),
        4429797: ("Rory Runner", 2, KANSAS_CITY),
    }
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(handler: MockHandler, tool: str, arguments: Any = None) -> CallToolResult:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    server = build_server(connect)
    result = anyio.run(server.call_tool, tool, arguments or {})
    assert isinstance(result, CallToolResult)
    return result


def structured(handler: MockHandler, tool: str, arguments: Any = None) -> Any:
    result = call(handler, tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


def answer(payload: Any) -> MockHandler:
    return lambda request: httpx.Response(200, json=payload)


def naming(payload: Any) -> MockHandler:
    """`payload` for the draft's own view, and the reads that name a player
    for every other."""

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params.get("view")
        if view == "mSettings":
            return httpx.Response(200, json=LEAGUE_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        return httpx.Response(200, json=payload)

    return handler


def schedule_body(**settings: Any) -> dict[str, Any]:
    return {
        "settings": {
            "draftSettings": {
                "type": "SNAKE",
                "orderType": "MANUAL",
                "timePerSelection": 90,
            }
            | settings
        },
        "draftDetail": {"drafted": False, "inProgress": False, "picks": []},
    }


@pytest.mark.usefixtures("configured")
def test_a_deleted_schedule_reports_no_time_rather_than_the_epoch() -> None:
    # ESPN removes both timestamps when the league is not full an hour ahead,
    # and a zero would read as a draft that already happened.
    window = structured(answer(schedule_body()), "espn_get_draft_schedule")

    assert window["date"] is None
    assert window["available_date"] is None


@pytest.mark.usefixtures("configured")
def test_the_draft_type_and_order_reach_the_agent() -> None:
    window = structured(
        answer(schedule_body(date=1788224400000, availableDate=1788220800000)),
        "espn_get_draft_schedule",
    )

    assert window["date"] == "2026-09-01T01:00:00Z"
    assert window["available_date"] == "2026-09-01T00:00:00Z"
    assert window["draft_type"] == "SNAKE"
    assert window["order_type"] == "MANUAL"


@pytest.mark.usefixtures("configured")
def test_the_league_the_installation_is_bound_to_is_the_one_read() -> None:
    # No tool takes a league, a season, or a team, so nothing else selects one.
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=schedule_body())

    structured(handler, "espn_get_draft_schedule")

    assert f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}" in str(seen[0])


def pick_body(
    overall: int,
    *,
    round_number: int,
    round_pick: int,
    lineup_slot: int,
    auto_type: int,
) -> dict[str, Any]:
    return {
        "overallPickNumber": overall,
        "roundId": round_number,
        "roundPickNumber": round_pick,
        "teamId": TEAM_ID + overall,
        "playerId": 4429795 + overall,
        "lineupSlotId": lineup_slot,
        "autoDraftTypeId": auto_type,
    }


def drafted(*picks: dict[str, Any]) -> MockHandler:
    return naming({"draftDetail": {"drafted": True, "picks": list(picks)}})


@pytest.mark.usefixtures("configured")
def test_a_pick_reaches_the_agent_as_the_seat_it_filled() -> None:
    results = structured(
        drafted(pick_body(3, round_number=2, round_pick=1, lineup_slot=6, auto_type=0)),
        "espn_get_draft_results",
    )

    # Every number is distinct, so a pair of fields read in the wrong order
    # reports a draft that never happened rather than passing unseen.
    assert results["picks"] == [
        {
            "overall_pick_number": 3,
            "round_number": 2,
            "round_pick_number": 1,
            "team_id": TEAM_ID + 3,
            "player_id": 4429798,
            "name": "Tyler Tightend",
            "position": "TE",
            "pro_team": "DET",
            "slot": "TE",
            "made_by": "owner",
        }
    ]


@pytest.mark.usefixtures("configured")
def test_an_id_nothing_has_decoded_keeps_its_number() -> None:
    # A name invented for one of these reads exactly like a name that was
    # decoded, and nothing downstream can tell the two apart.
    results = structured(
        drafted(
            pick_body(
                1,
                round_number=1,
                round_pick=1,
                lineup_slot=UNDECODED_SLOT,
                auto_type=9,
            ),
            pick_body(2, round_number=1, round_pick=2, lineup_slot=2, auto_type=2),
        ),
        "espn_get_draft_results",
    )

    assert [(pick["slot"], pick["made_by"]) for pick in results["picks"]] == [
        ("slot 22", "auto draft type 9"),
        ("RB", "autopick from queue"),
    ]
    # ESPN returned nothing for the first pick's player, and a name made up
    # for him would read as one it did.
    assert [
        (pick["name"], pick["position"], pick["pro_team"]) for pick in results["picks"]
    ] == [
        ("player 4429796", "unknown", "unknown"),
        ("Rory Runner", "RB", "KC"),
    ]


@pytest.mark.usefixtures("configured")
def test_a_stored_board_comes_back_in_the_order_espn_holds_it() -> None:
    stored = naming(
        {
            "id": TEAM_ID,
            "draftStrategy": {
                "draftList": [{"playerId": 4429795}, {"playerId": 3139477}]
            },
        }
    )

    assert structured(stored, "espn_get_draft_board") == {
        "result": [
            {
                "player_id": 4429795,
                "name": "Gale Gibbs",
                "position": "RB",
                "pro_team": "DET",
            },
            {
                "player_id": 3139477,
                "name": "Quinn Passer",
                "position": "QB",
                "pro_team": "KC",
            },
        ]
    }


@pytest.mark.usefixtures("configured")
def test_an_unconfigured_installation_is_named_rather_than_reported_as_broken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The failure the owner has to act on is that nothing is configured, and a
    # tool that merely broke would be retried instead.
    monkeypatch.delenv(PROFILE_PATH_VARIABLE)
    monkeypatch.setenv("HOME", "/nonexistent")

    with pytest.raises(ToolError, match="not_configured"):
        call(answer(schedule_body()), "espn_get_draft_schedule")


@pytest.mark.usefixtures("configured")
def test_a_refusal_reaches_the_agent_as_the_condition_espn_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # One status covers both a draft still to come and a draft already over, so
    # a refusal that arrived without its condition would be acted on as either.
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            json={
                "messages": ["Draft is already in progress."],
                "details": [{"type": "DRAFT_ALREADY_INPROGRESS"}],
            },
        )

    write = structured(handler, "espn_submit_draft_board", {"player_ids": [16800]})

    assert write == {
        "outcome": "refused",
        "board": None,
        "reason": "draft_in_progress",
    }


@pytest.mark.usefixtures("configured")
def test_a_write_the_installation_never_permitted_is_not_reported_as_one_made(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a write left the process")

    write = structured(handler, "espn_submit_draft_board", {"player_ids": [16800]})

    assert write == {"outcome": "not_submitted", "board": None, "reason": "disabled"}


@pytest.mark.usefixtures("configured")
def test_an_empty_board_is_refused_rather_than_sent_as_a_clearance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # ESPN reads an empty list as "clear the board", which would come back
    # accepted, having thrown away the list the owner was drafting from.
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a write left the process")

    with pytest.raises(ToolError):
        call(handler, "espn_submit_draft_board", {"player_ids": []})
