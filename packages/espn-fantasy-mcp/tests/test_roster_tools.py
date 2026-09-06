"""Which team the roster and standings tools answer about, and in what order."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    read_credentials,
)
from mcp.types import CallToolResult

type MockHandler = Callable[[httpx.Request], httpx.Response]

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
SEEDS = {1: 1, TEAM_ID: 3, 7: 2}


def team_body(team_id: int) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": "JST",
        "name": f"Team {team_id}",
        "owners": ["{SWID}"],
        "playoffSeed": SEEDS[team_id],
        "waiverRank": SEEDS[team_id],
        "record": {
            "overall": {
                "wins": 3,
                "losses": 1,
                "ties": 0,
                "pointsFor": 418.6,
                "pointsAgainst": 377.2,
            }
        },
    }


def roster_body(team_id: int) -> dict[str, Any]:
    return {
        "entries": [
            {
                "playerId": team_id * 100,
                "lineupSlotId": 2,
                "status": "NORMAL",
                "injuryStatus": "NORMAL",
                "playerPoolEntry": {
                    "id": team_id * 100,
                    "status": "ONTEAM",
                    "onTeamId": team_id,
                    "lineupLocked": False,
                    "rosterLocked": False,
                    "tradeLocked": False,
                    "player": {
                        "id": team_id * 100,
                        "fullName": f"Player {team_id * 100}",
                        "defaultPositionId": 2,
                        "eligibleSlots": [2, 20],
                        "proTeamId": 12,
                        "injured": False,
                        "injuryStatus": "ACTIVE",
                    },
                },
            }
        ]
    }


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": TEAM_ID})
    )
    credentials = tmp_path / "espn-credentials.json"
    credentials.write_text(json.dumps({"swid": "{SWID}", "espn_s2": "SYNTHETIC"}))
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(credentials))


def answer(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith(f"/teams/{TEAM_ID}"):
        return httpx.Response(200, json={"id": TEAM_ID, "roster": roster_body(TEAM_ID)})
    if request.url.params.get("view") == "mRoster":
        return httpx.Response(
            200,
            json={
                "teams": [
                    {"id": team_id, "roster": roster_body(team_id)} for team_id in SEEDS
                ]
            },
        )
    return httpx.Response(
        200,
        json={
            "teams": [team_body(team_id) for team_id in SEEDS],
            "members": [{"id": "{SWID}", "firstName": "Sam", "lastName": "Owner"}],
        },
    )


def recording(seen: list[httpx.Request]) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    return handler


def structured(handler: MockHandler, tool: str) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, {})
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_owner_s_team_is_the_one_the_profile_names() -> None:
    # Every team in the read carries the same owner and the same abbreviation,
    # so marking by anything but the profile's id lands on a team the owner
    # does not manage and reports it as theirs.
    standings = structured(answer, "espn_get_standings")["result"]

    assert [team["team_id"] for team in standings if team["is_yours"]] == [TEAM_ID]
    assert {tuple(team["owners"]) for team in standings} == {("Sam Owner",)}


@pytest.mark.usefixtures("configured")
def test_the_standings_are_ordered_by_seed_rather_than_by_espn_s_listing() -> None:
    # ESPN lists the teams in its own order, and every record here is
    # identical, so an unsorted table reads as a ranking and is not one. The
    # seeds are chosen so that no other key, and neither listing direction,
    # produces this answer.
    # A tuple return reaches the model wrapped under `result`.
    standings = structured(answer, "espn_get_standings")["result"]

    assert [team["team_id"] for team in standings] == [1, 7, 4]


@pytest.mark.usefixtures("configured")
def test_one_roster_is_this_team_s_and_is_read_through_its_own_sub_resource() -> None:
    seen: list[httpx.Request] = []

    roster = structured(recording(seen), "espn_get_roster")

    (request,) = seen
    assert request.url.path.endswith(f"/leagues/{LEAGUE_ID}/teams/{TEAM_ID}")
    assert roster["team_id"] == TEAM_ID


@pytest.mark.usefixtures("configured")
def test_every_roster_arrives_under_the_team_it_belongs_to() -> None:
    seen: list[httpx.Request] = []

    rosters = structured(recording(seen), "espn_get_all_rosters")["result"]

    # A team's own sub-resource answers with that team alone, so the league
    # document is the only read that reaches another team's roster.
    (request,) = seen
    assert request.url.path.endswith(f"/leagues/{LEAGUE_ID}")
    assert [
        (roster["team_id"], roster["entries"][0]["player"]["player_id"])
        for roster in rosters
    ] == [(team_id, team_id * 100) for team_id in SEEDS]
