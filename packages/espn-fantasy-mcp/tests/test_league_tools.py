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
                    "statId": 89,
                    "points": 0.0,
                    "pointsOverrides": {"16": 5.0},
                    "isReverseItem": False,
                },
                {
                    "statId": 9999,
                    "points": 3.0,
                    "pointsOverrides": {},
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


RENAMED = {"scoring_rules": "scoring", "roster": "lineup"}
"""Fields the settings tool renames on the way out, each an edit made here."""


@pytest.mark.usefixtures("configured")
def test_the_league_record_reaches_the_agent_whole_across_the_two_tools() -> None:
    # Equality rather than inclusion: a field landing in neither tool is one
    # the agent cannot ask for and cannot tell is gone, and holding one back
    # deliberately is a decision, made by changing this assertion.
    overview = structured("espn_get_league_overview")
    settings = structured("espn_get_league_settings")

    assert overview.keys() | settings.keys() == {
        RENAMED.get(field.name, field.name) for field in fields(League)
    }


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


@pytest.mark.usefixtures("configured")
def test_a_scoring_rule_names_its_category_rather_than_its_id() -> None:
    # ESPN names a category by id alone and publishes no table with it, so an
    # unnamed rule is one the agent cannot report or reason about. Stat 42 is
    # receiving yards and 89 is a defensive shutout, whose value ESPN carries
    # in the override with `points` left at zero.
    settings = structured("espn_get_league_settings")

    by_category = {line["category"]: line for line in settings["scoring"]}
    assert by_category["Receiving Yards"]["points"] == 0.1
    shutout = by_category["0 points allowed"]
    assert (shutout["points"], shutout["by_position"]) == (0.0, {"D/ST": 5.0})
    # A category outside the table stays legible as an id.
    assert "stat 9999" in by_category


@pytest.mark.usefixtures("configured")
def test_the_lineup_is_the_slots_this_league_fields() -> None:
    # ESPN lists every slot it defines, most of them zero, and names them in a
    # map beside the counts rather than on them.
    assert structured("espn_get_league_settings")["lineup"]["slots"] == {
        "QB": 1,
        "RB": 2,
        "D/ST": 1,
        "Bench": 7,
    }
