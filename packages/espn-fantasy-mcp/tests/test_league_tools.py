"""What the two league tools could drop or transpose on the way to the agent."""

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy import League
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    read_credentials,
)
from mcp.types import CallToolResult

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
CURRENT_WEEK = 5
CURRENT_MATCHUP = 3
FIRST_WEEK = 2
FINAL_WEEK = 16
PLAYOFF_TEAMS = 6
SIZE = 10

LEAGUE_BODY: dict[str, Any] = {
    "id": LEAGUE_ID,
    "seasonId": SEASON,
    "scoringPeriodId": CURRENT_WEEK,
    "status": {
        "currentMatchupPeriod": CURRENT_MATCHUP,
        "firstScoringPeriod": FIRST_WEEK,
        "finalScoringPeriod": FINAL_WEEK,
        "isActive": True,
    },
    "settings": {
        "name": "Synthetic",
        "size": SIZE,
        "scoringSettings": {
            "scoringType": "H2H_POINTS",
            "scoringItems": [
                {
                    "statId": 42,
                    "points": 0.1,
                    "pointsOverrides": {},
                    "isReverseItem": False,
                },
                {
                    "statId": 99,
                    "points": 0.0,
                    "pointsOverrides": {"16": 2.0},
                    "isReverseItem": False,
                },
            ],
        },
        "scheduleSettings": {"playoffTeamCount": PLAYOFF_TEAMS},
        "rosterSettings": {
            "lineupSlotCounts": {"0": 1, "2": 2, "16": 1, "20": 7},
            "lineupLocktimeType": "INDIVIDUAL_GAME",
            "rosterLocktimeType": "INDIVIDUAL_GAME",
            "isUsingUndroppableList": True,
        },
        "acquisitionSettings": {
            "acquisitionType": "WAIVERS_TRADITIONAL",
            "waiverOrderReset": True,
            "waiverHours": 24,
            "waiverProcessDays": ["WEDNESDAY"],
            "waiverProcessHour": 9,
            "isUsingAcquisitionBudget": False,
            "acquisitionBudget": 100,
            "minimumBid": 0,
            "acquisitionLimit": -1,
            "matchupAcquisitionLimit": -1,
            "matchupLimitPerScoringPeriod": False,
        },
        "tradeSettings": {
            "deadlineDate": 1788224400000,
            "max": -1,
            "revisionHours": 24,
            "vetoVotesRequired": 4,
        },
    },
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


def structured(tool: str) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json=LEAGUE_BODY)
            ),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, {})
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


WITHHELD = {"waiver_status"}
"""Fields the tools deliberately do not carry. Where waiver processing has got
to is read by the service that records it and by nothing the agent does; it
reaches a tool when a workflow acts on it."""


@pytest.mark.usefixtures("configured")
def test_the_league_record_reaches_the_agent_whole_across_the_two_tools() -> None:
    # Equality rather than inclusion: a field landing in neither tool is one
    # the agent cannot ask for and cannot tell is gone, and holding one back
    # deliberately is a decision, made by changing this assertion.
    overview = structured("espn_get_league_overview")
    settings = structured("espn_get_league_settings")

    assert (
        overview.keys() | settings.keys()
        == {field.name for field in fields(League)} - WITHHELD
    )


@pytest.mark.usefixtures("configured")
def test_the_overview_counts_and_periods_are_not_each_other() -> None:
    # Every count and period is a bare integer, so a pair transposed on the
    # way out plans against the wrong week or the wrong league and raises
    # nothing.
    assert structured("espn_get_league_overview") == {
        "league_id": LEAGUE_ID,
        "name": "Synthetic",
        "season": SEASON,
        "size": SIZE,
        "current_scoring_period": CURRENT_WEEK,
        "current_matchup_period": CURRENT_MATCHUP,
        "first_scoring_period": FIRST_WEEK,
        "final_scoring_period": FINAL_WEEK,
        "playoff_team_count": PLAYOFF_TEAMS,
        "is_active": True,
    }
