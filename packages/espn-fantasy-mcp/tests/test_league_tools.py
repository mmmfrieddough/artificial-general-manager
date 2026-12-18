"""What the two league tools could drop or transpose on the way to the agent."""

from collections.abc import Callable
from dataclasses import fields
from datetime import UTC, datetime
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


WEEKLY_RUN = datetime(2026, 10, 14, 7, 0, tzinfo=UTC)
MIDWEEK_RUN = datetime(2026, 10, 9, 7, 0, tzinfo=UTC)
EARLY_KICKOFF = datetime(2026, 10, 11, 17, 0, tzinfo=UTC)
LATE_KICKOFF = datetime(2026, 10, 11, 20, 25, tzinfo=UTC)


def waiver_entry(player_id: int, clears: datetime) -> dict[str, Any]:
    return {
        "id": player_id,
        "status": "WAIVERS",
        "onTeamId": 0,
        "waiverProcessDate": int(clears.timestamp() * 1000),
        "lineupLocked": False,
        "rosterLocked": False,
        "tradeLocked": False,
        "player": {
            "id": player_id,
            "fullName": f"Player {player_id}",
            "defaultPositionId": 2,
            "eligibleSlots": [2, 23],
            "proTeamId": 8,
            "injured": False,
            "droppable": True,
        },
    }


# One player clears earlier than the rest, so the soonest run and the one most
# players share differ.
WAIVERS_BODY = {
    "players": [
        waiver_entry(1, MIDWEEK_RUN),
        waiver_entry(2, WEEKLY_RUN),
        waiver_entry(3, WEEKLY_RUN),
    ]
}


def nfl_game(game_id: int, home: int, away: int, at: datetime | None) -> dict[str, Any]:
    return {
        "id": game_id,
        "scoringPeriodId": CURRENT_WEEK,
        "homeProTeamId": home,
        "awayProTeamId": away,
        "startTimeTBD": at is None,
        "date": int((at or EARLY_KICKOFF).timestamp() * 1000),
        "validForLocking": True,
    }


GAMES = [
    nfl_game(1, 1, 2, EARLY_KICKOFF),
    nfl_game(2, 3, 4, EARLY_KICKOFF),
    nfl_game(3, 5, 6, LATE_KICKOFF),
    nfl_game(4, 7, 8, None),
]

# Every game is listed under both of its teams, as ESPN sends it.
NFL_BODY = {
    "settings": {
        "proTeams": [
            {
                "id": team,
                "abbrev": f"T{team}",
                "byeWeek": 9,
                "proGamesByScoringPeriod": {str(CURRENT_WEEK): [game]},
            }
            for game in GAMES
            for team in (game["homeProTeamId"], game["awayProTeamId"])
        ]
    }
}


def answering(
    league: dict[str, Any] = LEAGUE_BODY, waivers: dict[str, Any] = WAIVERS_BODY
) -> Callable[[httpx.Request], httpx.Response]:
    def answer(request: httpx.Request) -> httpx.Response:
        view = request.url.params.get("view")
        if view == "kona_player_info":
            return httpx.Response(200, json=waivers)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        return httpx.Response(200, json=league)

    return answer


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def structured(
    tool: str, answer: Callable[[httpx.Request], httpx.Response] | None = None
) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(answer or answering()),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, {})
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


RENAMED = {"scoring_rules": "scoring", "roster": "lineup"}
"""Fields the settings tool renames on the way out."""

DERIVED = {"next_waiver_run", "weeks"}
"""Fields the overview reads from the pool and the NFL schedule, not the league."""


@pytest.mark.usefixtures("configured")
def test_the_league_record_reaches_the_agent_whole_across_the_two_tools() -> None:
    # Equality rather than inclusion: a field landing in neither tool is one
    # the agent cannot ask for and cannot tell is gone, and holding one back
    # deliberately is a decision, made by changing this assertion.
    overview = structured("espn_get_league_overview")
    settings = structured("espn_get_league_settings")

    assert overview.keys() | settings.keys() == DERIVED | {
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
        "next_waiver_run": "2026-10-09T07:00:00Z",
        "weeks": [
            {"scoring_period": 4, "kickoffs": [], "untimed_games": 0},
            {
                "scoring_period": 5,
                "kickoffs": [
                    {"at": "2026-10-11T17:00:00Z", "games": 2},
                    {"at": "2026-10-11T20:25:00Z", "games": 1},
                ],
                "untimed_games": 1,
            },
            {"scoring_period": 6, "kickoffs": [], "untimed_games": 0},
        ],
    }


@pytest.mark.usefixtures("configured")
def test_the_next_waiver_run_is_empty_without_anyone_on_waivers() -> None:
    # Every waiver job is timed from this, so a run invented where there is
    # none schedules checks against a night nothing processes.
    nobody = structured("espn_get_league_overview", answering(waivers={"players": []}))

    assert nobody["next_waiver_run"] is None


@pytest.mark.usefixtures("configured")
def test_the_weeks_stop_at_the_season_rather_than_reporting_one_outside_it() -> None:
    # A week outside the season carries no kickoffs, so reporting one reads as
    # a week without games.
    opening = league_body(
        scoring_period=FIRST_WEEK,
        first_period=FIRST_WEEK,
        final_period=FINAL_WEEK,
        lineup_slot_counts={"0": 1},
    )

    overview = structured("espn_get_league_overview", answering(league=opening))

    assert [week["scoring_period"] for week in overview["weeks"]] == [
        FIRST_WEEK,
        FIRST_WEEK + 1,
    ]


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
def test_the_lineup_is_the_slots_this_league_fields() -> None:
    # ESPN lists every slot it defines, most of them zero, and names them in a
    # map beside the counts rather than on them.
    assert structured("espn_get_league_settings")["lineup"]["slots"] == {
        "QB": 1,
        "RB": 2,
        "D/ST": 1,
        "Bench": 7,
    }


@pytest.mark.usefixtures("configured")
def test_the_position_limits_name_the_positions_a_football_league_fields() -> None:
    # ESPN keys a limit by position id, a different space from the slots
    # beside it: position 4 is a tight end where slot 4 is a receiver. Its
    # other ids, which no player here carries, are left out.
    assert structured("espn_get_league_settings")["lineup"]["position_limits"] == {
        "QB": 4,
        "RB": 8,
        "WR": None,
        "TE": 3,
        "K": 1,
        "D/ST": None,
    }


@pytest.mark.usefixtures("configured")
def test_the_tiebreakers_reach_the_agent_with_what_they_compare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scoring = LEAGUE_BODY["settings"]["scoringSettings"]
    monkeypatch.setitem(scoring, "matchupTieRule", "SLOT_POINTS")
    monkeypatch.setitem(scoring, "matchupTieRuleBy", 20)

    assert structured("espn_get_league_settings")["standings"] == {
        "seeding_tiebreaker": "TOTAL_POINTS_SCORED",
        "matchup_tie": {"rule": "SLOT_POINTS", "compares": "Bench"},
        "playoff_matchup_tie": {"rule": "NONE", "compares": None},
        "playoff_reseed": False,
        "consolation_ladder": True,
    }
