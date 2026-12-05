"""A lineup two points short of the best one reads exactly like the best one.

What the engine's suite cannot see is which figures reached it. The projection
ESPN attaches for the season sits beside the one for this week and is seventeen
times it, the kickoff that freezes a seat comes from a schedule no agent-facing
read publishes, and a scenario's players cross as a list. Each of those,
dropped or swapped, answers with a lineup that looks ordinary.
"""

from copy import deepcopy
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import OTHER_TEAM_ID, TEAM_ID, connection, games_feed, install
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER, BENCH_RUNNER = 101, 102, 103, 104
WEEKS = 17
"""What the fixture's season figures are spread over, so a week is a
seventeenth of one and the two surfaces cannot be mistaken for each other."""


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(
        build_server(connection(), games_feed()).call_tool, tool, arguments
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.fixture
def unprojected_bench_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    """ESPN publishes no figure at all for the bench runner this week.

    The season line stays, since that is the shape a player ESPN has not
    projected arrives in rather than a roster read that failed.
    """
    rosters = deepcopy(league_fixture.ROSTERS)
    for _, entry in rosters[TEAM_ID]:
        if entry["id"] == BENCH_RUNNER:
            entry["player"]["stats"] = [
                line
                for line in entry["player"]["stats"]
                if line["statSplitTypeId"] == 0
            ]
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)


def held(placements: list[dict[str, Any]], slot: str) -> set[int]:
    return {p["player_id"] for p in placements if p["slot"] == slot}


@pytest.mark.usefixtures("configured")
def test_the_seat_whose_game_has_started_is_kept_and_priced_apart() -> None:
    # The quarterback kicked off an hour ago. Nothing the agent can read says
    # so, and a lineup that moves him is refused by the platform after the
    # write is spent.
    best = call("fantasy_optimize_current_lineup")

    assert held(best["placements"], "QB") == {LOCKED_QUARTERBACK}
    assert best["changes"] == []
    assert best["locked_points"] == pytest.approx(300 / WEEKS)
    assert best["deadline"]["locked"] == []


@pytest.mark.usefixtures("configured")
def test_the_lineup_is_scored_on_this_week_and_not_on_the_season() -> None:
    # Both figures are on the same roster read. The season one gives a lineup
    # the same shape and every total in it seventeen times too large.
    best = call("fantasy_optimize_current_lineup")

    assert best["recommended_points"] == pytest.approx((200 + 150) / WEEKS)
    assert best["recommended_gain"] == pytest.approx(0.0)


@pytest.mark.usefixtures("configured")
def test_a_scenario_carries_the_players_it_names() -> None:
    # Dropped on the way in, both scenarios are the unconstrained answer again
    # and come back costing nothing, which is what an owner reads as a lineup
    # with no exposure in it.
    compared = call(
        "fantasy_compare_lineup_scenarios",
        scenarios=[
            {"name": "the flex runner is out", "without": [FLEX_RUNNER]},
            {"name": "start the bench runner", "require": [BENCH_RUNNER]},
        ],
    )
    fallback, forced = compared["scenarios"]

    assert held(fallback["lineup"]["placements"], "FLEX") == {BENCH_RUNNER}
    assert fallback["cost"] == pytest.approx((150 - 100) / WEEKS)
    assert held(forced["lineup"]["placements"], "FLEX") == {BENCH_RUNNER}
    assert forced["cost"] == pytest.approx((150 - 100) / WEEKS)
    assert [
        (seat["slot"], seat["player_id"], seat["name"], seat["position"])
        for seat in compared["baseline"]["placements"]
    ] == [
        ("QB", LOCKED_QUARTERBACK, "Player 101", "QB"),
        ("RB", RUNNER, "Player 102", "RB"),
        ("FLEX", FLEX_RUNNER, "Player 103", "RB"),
    ]


@pytest.mark.usefixtures("configured", "unprojected_bench_runner")
def test_a_total_over_a_seat_carrying_no_figure_reaches_the_agent_as_nothing() -> None:
    # Requiring him is the only way to seat him, and what this file can see
    # that the engine's suite cannot is whether the withheld total crosses as
    # a null.
    compared = call(
        "fantasy_compare_lineup_scenarios",
        scenarios=[{"name": "start the bench runner", "require": [BENCH_RUNNER]}],
    )
    forced = compared["scenarios"][0]

    assert BENCH_RUNNER in {p["player_id"] for p in forced["lineup"]["placements"]}
    assert forced["lineup"]["recommended_points"] is None
    assert forced["lineup"]["recommended_gain"] is None
    assert forced["lineup"]["unprojected"] == [
        {
            "player_id": BENCH_RUNNER,
            "name": "Player 104",
            "position": "RB",
            "pro_team": "DET",
        }
    ]
    assert forced["cost"] is None


def designate(monkeypatch: pytest.MonkeyPatch, player_id: int, token: str) -> None:
    for _, entry in league_fixture.ROSTERS[TEAM_ID]:
        if entry["id"] == player_id:
            monkeypatch.setitem(entry["player"], "injuryStatus", token)


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("token", ["OUT", "INJURY_RESERVE", "SUSPENSION"])
def test_a_starter_espn_has_ruled_out_gives_up_his_seat(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    # ESPN still publishes his figure, so nothing but the designation on the
    # roster read says the seat scores nothing.
    designate(monkeypatch, FLEX_RUNNER, token)

    best = call("fantasy_optimize_current_lineup")

    assert held(best["placements"], "FLEX") == {BENCH_RUNNER}
    assert [p["player_id"] for p in best["ruled_out"]] == [FLEX_RUNNER]
    assert best["recommended_gain"] == pytest.approx(100 / WEEKS)


@pytest.mark.usefixtures("configured")
def test_a_starter_in_doubt_keeps_his_seat(monkeypatch: pytest.MonkeyPatch) -> None:
    # A forecast is priced by holding him out in a scenario. Benching him here
    # would be a discount on his projection by another name.
    designate(monkeypatch, FLEX_RUNNER, "QUESTIONABLE")

    best = call("fantasy_optimize_current_lineup")

    assert held(best["placements"], "FLEX") == {FLEX_RUNNER}
    assert best["ruled_out"] == []


@pytest.mark.usefixtures("configured")
def test_the_chance_against_the_lineup_as_set_is_the_calculator_s() -> None:
    # Both are the same lineups named to the same calculation, so a lineup
    # the optimizer calls better is better by the figure the agent can check.
    best = call("fantasy_optimize_current_lineup")
    chances = best["win_chance"]
    as_set = chances["against"][0]
    calculated = call(
        "fantasy_calculate_win_chance",
        starters=[LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER],
        opponent_starters=[201, 202, 203],
    )

    assert chances["opponent_team_id"] == OTHER_TEAM_ID
    assert [version["opponent_lineup"] for version in chances["against"]] == [
        "as set",
        "obvious fixes",
        "best by points",
    ]
    assert as_set["opponent_changes"] == []
    assert as_set["points_lineup_chance"] == pytest.approx(calculated["win_chance"])
    assert as_set["win_chance"] >= as_set["points_lineup_chance"]


@pytest.mark.usefixtures("configured")
def test_an_opponent_starting_a_player_ruled_out_is_played_with_him_replaced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rosters = deepcopy(league_fixture.ROSTERS)
    for _, entry in rosters[OTHER_TEAM_ID]:
        if entry["id"] == 203:
            entry["player"]["injuryStatus"] = "OUT"
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)

    against = call("fantasy_optimize_current_lineup")["win_chance"]["against"]
    as_set, fixed = against[0], against[1]

    assert {
        (move["player_id"], move["from_slot"], move["to_slot"])
        for move in fixed["opponent_changes"]
    } == {(203, "FLEX", None), (204, None, "FLEX")}
    assert fixed["points_lineup_chance"] < as_set["points_lineup_chance"]
