"""What the two league tools could drop or transpose on the way to the agent."""

from dataclasses import fields
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy import League
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import read_credentials
from mcp.types import CallToolResult
from synthetic import LEAGUE_ID, SEASON, install, league_body

CURRENT_WEEK = 5
CURRENT_MATCHUP = 3
FIRST_WEEK = 2
FINAL_WEEK = 16
PLAYOFF_TEAMS = 6
SIZE = 10


LEAGUE_BODY = league_body(
    scoring_period=CURRENT_WEEK,
    current_matchup=CURRENT_MATCHUP,
    first_period=FIRST_WEEK,
    final_period=FINAL_WEEK,
    playoff_teams=PLAYOFF_TEAMS,
    size=SIZE,
    # Slot 17 is one ESPN defines and this league does not field.
    lineup_slot_counts={"0": 1, "2": 2, "16": 1, "17": 0, "20": 7},
    scoring_items=[
        {"statId": 42, "points": 0.1, "pointsOverrides": {}, "isReverseItem": False},
        {
            "statId": 89,
            "points": 0.0,
            "pointsOverrides": {"16": 5.0},
            "isReverseItem": False,
        },
        {"statId": 9999, "points": 3.0, "pointsOverrides": {}, "isReverseItem": False},
    ],
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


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
"""Fields the settings tool renames on the way out."""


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
    # unnamed rule is one the agent cannot report or reason about.
    settings = structured("espn_get_league_settings")

    by_category = {line["category"]: line for line in settings["scoring"]}
    assert by_category["Receiving Yards"]["points"] == 0.1
    shutout = by_category["0 points allowed"]
    assert (shutout["points"], shutout["by_position"]) == (0.0, {"D/ST": 5.0})
    # A category outside the table stays legible as an id.
    assert "stat 9999" in by_category


@pytest.mark.usefixtures("configured")
def test_whether_a_vote_is_possible_reaches_the_agent_with_the_two_numbers() -> None:
    # ESPN states this nowhere, so the derived answer is the only thing saying
    # whether a vote can be cast on another team's trade at all.
    trade = structured("espn_get_league_settings")["trade"]

    assert trade["veto_vote_possible"] is True
    assert (trade["review_window_hours"], trade["veto_votes_required"]) == (24, 4)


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
