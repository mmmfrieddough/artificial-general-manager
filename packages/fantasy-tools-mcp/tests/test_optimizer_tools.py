"""A lineup two points short of the best one reads exactly like the best one.

What the engine's suite cannot see is which figures reached it. The projection
ESPN attaches for the season sits beside the one for this week and is seventeen
times it, the kickoff that freezes a seat comes from a schedule no agent-facing
read publishes, and a scenario's players cross as a list. Each of those,
dropped or swapped, answers with a lineup that looks ordinary.
"""

from pathlib import Path
from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import connection, install
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER, BENCH_RUNNER = 101, 102, 103, 104
WEEKS = 17
"""What the fixture's season figures are spread over, so a week is a
seventeenth of one and the two surfaces cannot be mistaken for each other."""


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection()).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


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
    assert best["gain"] == pytest.approx(0.0)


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
    assert compared["baseline"]["placements"] == [
        {"slot": "QB", "player_id": LOCKED_QUARTERBACK},
        {"slot": "RB", "player_id": RUNNER},
        {"slot": "FLEX", "player_id": FLEX_RUNNER},
    ]
