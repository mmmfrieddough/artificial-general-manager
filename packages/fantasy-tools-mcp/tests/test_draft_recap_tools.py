"""Recap numbers that arrive as operands rather than as results.

A quantity the engine derives in a property is invisible to the tool schema, so
it reaches the model as two figures to subtract, and a missing one arrives as a
zero. What each number is worth is the engine's suite; that it survives the
boundary at all is here.
"""

from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from mcp.types import CallToolResult

POOL = [
    {"player_id": 101, "position": "QB", "expected_points": 300.0, "draft_rank": 1},
    {"player_id": 102, "position": "RB", "expected_points": 280.0, "draft_rank": 2},
    {"player_id": 103, "position": "WR", "expected_points": 270.0, "draft_rank": 3},
    {"player_id": 104, "position": "K", "expected_points": 130.0, "draft_rank": 4},
    {"player_id": 105, "position": "QB", "expected_points": 220.0, "draft_rank": 5},
    {"player_id": 106, "position": "RB", "expected_points": 210.0, "draft_rank": 6},
    {"player_id": 107, "position": "WR", "expected_points": 205.0, "draft_rank": 7},
    {"player_id": 108, "position": "K", "expected_points": 128.0, "draft_rank": 8},
    {"player_id": 109, "position": "QB", "expected_points": 180.0, "draft_rank": 9},
    {"player_id": 110, "position": "RB", "expected_points": 200.0, "draft_rank": 10},
    {"player_id": 111, "position": "WR", "expected_points": 190.0, "draft_rank": 11},
    {"player_id": 112, "position": "K", "expected_points": 110.0, "draft_rank": 12},
]

OWNER = 1
OWNER_PICKS = (1, 4, 5)
"""The first seat of a two-team snake, which is where the owner drafts here."""


def call(tool: str, **arguments: Any) -> Any:
    server = build_server()
    result = anyio.run(server.call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


BOARD = call(
    "fantasy_build_draft_board",
    candidates=POOL,
    teams=2,
    rounds=3,
    quarterback_slots=1,
    superflex_slots=0,
)


def picks(*taken: int) -> list[dict[str, int]]:
    return [
        {
            "overall_pick_number": number,
            "team_id": OWNER if number in OWNER_PICKS else OWNER + 1,
            "player_id": player_id,
        }
        for number, player_id in enumerate(taken, start=1)
    ]


def calibrate(*taken: int) -> dict[str, Any]:
    calibration = call("fantasy_calibrate_baselines", board=BOARD, picks=picks(*taken))
    return {found["position"]: found for found in calibration["result"]}


def test_the_baseline_error_arrives_computed_and_signed() -> None:
    # The room skipped the kicker the board expected to go and reached past it
    # for a second receiver, moving replacement in opposite directions.
    calibration = calibrate(101, 102, 103, 105, 106, 107)

    assert calibration["WR"]["error"] < 0 < calibration["K"]["error"]
    for found in calibration.values():
        assert found["error"] == pytest.approx(found["actual"] - found["predicted"])


def test_a_position_the_room_emptied_is_unmeasured_rather_than_wrong_by_zero() -> None:
    calibration = calibrate(101, 102, 103, 104, 108, 112)

    assert calibration["K"]["actual"] is None
    assert calibration["K"]["error"] is None


def test_a_deviation_carries_its_cost_and_says_when_there_is_none() -> None:
    # The owner takes the runner over the quarterback the board wanted, then a
    # player the board never carried at all.
    log = call(
        "fantasy_build_deviation_log",
        board=BOARD,
        picks=picks(102, 101, 103, 999, 105, 106),
        team_id=OWNER,
    )

    priced, unpriced = log["result"]
    assert priced["value_forgone"] == pytest.approx(
        priced["best_available"]["value"] - priced["taken"]["value"]
    )
    assert unpriced["taken"] is None
    assert unpriced["value_forgone"] is None


QUARTERBACK, FLEX = 1, 7
"""Slot ids of the test's own, since the solve matches them and reads nothing
into them."""


def player(player_id: int, slot: int, points: float) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "eligible_slots": [slot],
        "adjusted_points": points,
        "raw_points": points,
    }


def test_a_roster_is_worth_its_lineup_and_its_discounted_bench_together() -> None:
    ranking = call(
        "fantasy_rank_rosters",
        rosters={
            10: [
                player(11, QUARTERBACK, 200.0),
                player(12, FLEX, 150.0),
                player(13, FLEX, 100.0),
            ],
            20: [player(21, QUARTERBACK, 180.0), player(22, FLEX, 150.0)],
        },
        starting_slots={QUARTERBACK: 1, FLEX: 1},
    )

    leader = ranking["adjusted"][0]["lineup"]
    assert leader["bench_points"] > 0
    assert leader["points"] == pytest.approx(
        leader["starting_points"] + leader["bench_points"]
    )
