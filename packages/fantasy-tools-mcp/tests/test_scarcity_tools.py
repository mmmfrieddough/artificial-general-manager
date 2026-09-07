"""Shortages read off the league rather than off the roster in front of them.

What the engine's suite cannot see is which league facts reached it: the
injured reserve place ESPN carries beside the roster's own, the bye no
agent-facing read publishes, the flex seat that belongs to no single position,
and the pool token that calls a free agent `ONTEAM`. Each of those, misread,
answers with a grid that looks ordinary.
"""

import copy
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import (
    LATE_TEAM,
    OTHER_TEAM_ID,
    PERIOD,
    TEAM_ID,
    connection,
    install,
    player,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, FLEX_RUNNER, BENCH_RUNNER = 101, 103, 104
RESERVE_RUNNER = 106
BEST_FREE_QUARTERBACK, SECOND_FREE_QUARTERBACK = 300, 301
BEST_FREE_RUNNER = 302
WEEKS = 17
"""The games a season projection assumes, which is what the weekly figure
beside it is not."""

BYE_PERIOD = 6
"""The locked quarterback's club takes its week off here."""


RULED_OUT, ON_RESERVE = "OUT", "INJURY_RESERVE"
UNPLAYABLE_QUARTERBACK = 400


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def designate(entry: dict[str, Any], token: str) -> dict[str, Any]:
    marked = copy.deepcopy(entry)
    marked["player"]["injuryStatus"] = token
    return marked


@pytest.fixture
def unplayable_free_quarterback(monkeypatch: pytest.MonkeyPatch) -> None:
    """A free agent ESPN has ruled out, projected above everyone available."""
    entry = designate(
        player(
            UNPLAYABLE_QUARTERBACK,
            "QB",
            team_id=0,
            pro_team_id=LATE_TEAM,
            season_points=900.0,
        ),
        RULED_OUT,
    )
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, entry]
    )


def mark_bench_runner(monkeypatch: pytest.MonkeyPatch, token: str) -> None:
    """Put a designation on the third runner, who starts nowhere."""
    rosters = copy.deepcopy(league_fixture.ROSTERS)
    rosters[TEAM_ID] = [
        (slot, designate(entry, token) if entry["id"] == BENCH_RUNNER else entry)
        for slot, entry in rosters[TEAM_ID]
    ]
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection()).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def cell(rows: list[Any], team_id: int, position: str, period: int) -> Any:
    return next(
        row
        for row in rows
        if row["team_id"] == team_id
        and row["position"] == position
        and row["scoring_period"] == period
    )


@pytest.mark.usefixtures("configured")
def test_replacement_is_priced_on_the_week_rather_than_on_the_season() -> None:
    # The season projection sits beside the weekly one in the same read, and
    # taking it would make every baseline here seventeen times too large while
    # leaving the ranking in exactly the same order.
    ranking = call("fantasy_rank_available_players")

    quarterbacks = next(
        market for market in ranking["markets"] if market["position"] == "QB"
    )
    assert quarterbacks["replacement_baseline"] == pytest.approx(60.0 / WEEKS)
    assert quarterbacks["outlier_gap"] == pytest.approx(20.0 / WEEKS)


@pytest.mark.usefixtures("configured")
def test_only_players_nobody_holds_price_replacement() -> None:
    # This league's own bodies carry `ONTEAM` for a free agent too, so a pool
    # read off the availability token would price replacement against the
    # rostered quarterback and put every baseline out of reach.
    ranking = call("fantasy_rank_available_players")

    assert ranking["pool_size"] == 6
    assert {entry["player_id"] for entry in ranking["entries"]} == {
        300,
        301,
        302,
        303,
        304,
        305,
    }


@pytest.mark.usefixtures("configured")
def test_each_position_leader_sits_at_its_own_replacement() -> None:
    ranking = call("fantasy_rank_available_players")

    values = {
        entry["player_id"]: entry["value_over_replacement"]
        for entry in ranking["entries"]
    }
    assert values[BEST_FREE_QUARTERBACK] == 0.0
    assert values[BEST_FREE_RUNNER] == 0.0
    assert values[SECOND_FREE_QUARTERBACK] == pytest.approx(-20.0 / WEEKS)


@pytest.mark.usefixtures("configured")
def test_narrowing_the_positions_returns_fewer_rows_and_the_same_baseline() -> None:
    whole = call("fantasy_rank_available_players")
    runners = call("fantasy_rank_available_players", positions=["RB"])

    assert [market["position"] for market in runners["markets"]] == ["RB"]
    assert runners["pool_size"] == whole["pool_size"]
    assert runners["returned"] == 2
    assert next(
        market for market in runners["markets"] if market["position"] == "RB"
    ) == next(market for market in whole["markets"] if market["position"] == "RB")


@pytest.mark.usefixtures("configured")
def test_a_position_nothing_is_ranked_at_is_refused() -> None:
    with pytest.raises(ToolError, match="nothing is ranked at PUNTER"):
        call("fantasy_rank_available_players", positions=["PUNTER"])


@pytest.mark.usefixtures("configured")
def test_the_flex_seat_is_demanded_of_neither_position_that_fills_it() -> None:
    # This lineup fields a quarterback, a runner and a flex. Reading the flex
    # as a required start at both the positions eligible for it would demand
    # the same spare player twice and read every team as short.
    horizon = call("fantasy_calculate_coverage_horizon")

    assert horizon["required"] == {"QB": 1, "RB": 1}


@pytest.mark.usefixtures("configured")
def test_the_player_on_injured_reserve_fills_no_seat() -> None:
    horizon = call("fantasy_calculate_coverage_horizon")

    runners = cell(horizon["rows"], TEAM_ID, "RB", PERIOD)
    assert RESERVE_RUNNER not in runners["players"]
    assert runners["players"] == [102, FLEX_RUNNER, BENCH_RUNNER]


@pytest.mark.usefixtures("configured")
def test_a_bye_the_only_quarterback_takes_leaves_the_lineup_unfillable() -> None:
    # The bye comes from the NFL schedule this tool reads; no agent-facing read
    # publishes one, so a horizon built from the agent's own reads could only
    # carry this roster forward unchanged.
    horizon = call("fantasy_calculate_coverage_horizon")

    assert cell(horizon["rows"], TEAM_ID, "QB", PERIOD)["coverage"] == 0
    assert cell(horizon["rows"], TEAM_ID, "QB", BYE_PERIOD)["coverage"] == -1
    assert horizon["weeks"] == [4, 5, 6, 7]


@pytest.mark.usefixtures("configured")
def test_a_locked_starter_still_fills_the_seat_he_holds() -> None:
    # His game has begun and he is the only quarterback on the roster, so
    # counting a lock as an absence would report a lineup that cannot be
    # filled when it is already filled.
    horizon = call("fantasy_calculate_coverage_horizon")

    assert cell(horizon["rows"], TEAM_ID, "QB", PERIOD)["players"] == [
        LOCKED_QUARTERBACK
    ]


@pytest.mark.usefixtures("configured")
def test_the_survey_returns_both_tails_and_counts_the_middle_it_dropped() -> None:
    survey = call("fantasy_survey_positional_market")

    assert survey["grid_size"] == 24
    assert survey["omitted"] == 4
    assert survey["truncated"] == 0
    # The rival starts one receiver and holds three, which is the surplus a
    # deficit-only survey would hide from trade discovery.
    assert cell(survey["rows"], OTHER_TEAM_ID, "WR", PERIOD)["coverage"] == 3
    assert cell(survey["rows"], TEAM_ID, "QB", BYE_PERIOD)["coverage"] == -1
    assert survey["near_miss"] == 1
    assert survey["surplus_floor"] == 3


@pytest.mark.usefixtures("configured")
def test_the_survey_leads_with_what_sits_furthest_past_a_threshold() -> None:
    survey = call("fantasy_survey_positional_market")

    first = survey["rows"][0]
    assert (first["team_id"], first["position"], first["scoring_period"]) == (
        TEAM_ID,
        "QB",
        BYE_PERIOD,
    )


@pytest.mark.usefixtures("configured")
def test_a_horizon_past_what_this_answers_over_is_refused() -> None:
    with pytest.raises(ToolError, match="a horizon of 40 weeks"):
        call("fantasy_calculate_coverage_horizon", weeks=40)


@pytest.mark.usefixtures("configured", "unplayable_free_quarterback")
def test_a_free_agent_espn_has_ruled_out_sets_no_replacement_baseline() -> None:
    # Replacement is the single best player left, so one nobody can start
    # would price every quarterback in the league against a claim that cannot
    # be made.
    ranking = call("fantasy_rank_available_players")

    quarterbacks = next(
        market for market in ranking["markets"] if market["position"] == "QB"
    )
    assert quarterbacks["replacement_baseline"] == pytest.approx(60.0 / WEEKS)
    assert UNPLAYABLE_QUARTERBACK not in {
        entry["player_id"] for entry in ranking["entries"]
    }


@pytest.mark.usefixtures("configured")
def test_a_designation_naming_one_game_reaches_the_week_in_play_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mark_bench_runner(monkeypatch, RULED_OUT)

    horizon = call("fantasy_calculate_coverage_horizon")

    assert cell(horizon["rows"], TEAM_ID, "RB", PERIOD)["startable"] == 2
    assert cell(horizon["rows"], TEAM_ID, "RB", PERIOD + 1)["startable"] == 3


@pytest.mark.usefixtures("configured")
def test_a_designation_naming_a_standing_reaches_every_week(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Injured reserve and a suspension hold a player out until they are
    # lifted, so carrying them for one week alone would report cover that a
    # bye week later cannot call on.
    mark_bench_runner(monkeypatch, ON_RESERVE)

    horizon = call("fantasy_calculate_coverage_horizon")

    assert [row["startable"] for row in horizon["rows"] if row["position"] == "RB"] == [
        2,
        2,
        2,
        2,
    ]


@pytest.mark.usefixtures("configured")
def test_the_limit_is_per_position_so_no_position_loses_its_best() -> None:
    # Every position's best available sits at a value over replacement of
    # zero, so one cut over the whole pool would return whichever positions
    # happened to be packed tightly and hide the leaders of the rest.
    ranking = call("fantasy_rank_available_players", limit=1)

    assert [entry["position"] for entry in ranking["entries"]] == ["QB", "RB", "WR"]
    assert ranking["returned"] == 3


@pytest.mark.usefixtures("configured")
def test_naming_no_position_at_all_is_refused_rather_than_answered_empty() -> None:
    with pytest.raises(ToolError, match="no positions to rank"):
        call("fantasy_rank_available_players", positions=[])
