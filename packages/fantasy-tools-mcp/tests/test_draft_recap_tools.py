"""Recap numbers that arrive as operands rather than as results.

A quantity the engine derives in a property is invisible to the tool schema, so
it reaches the model as two figures to subtract or not at all, and a missing one
arrives as a zero.
"""

from typing import Any

import anyio
import pytest
from fantasy_engine.availability import VACANT_SLOT_SHARE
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


def baseline(calibration: Any, position: str) -> Any:
    return next(
        found for found in calibration["result"] if found["position"] == position
    )


def test_the_baseline_error_arrives_computed_and_signed() -> None:
    # The room skipped the kicker the board expected to go and reached past it
    # for a second receiver, moving replacement in opposite directions.
    calibration = call(
        "fantasy_calibrate_baselines",
        board=BOARD,
        picks=picks(101, 102, 103, 105, 106, 107),
    )

    assert baseline(calibration, "WR")["error"] == pytest.approx(-15.0)
    assert baseline(calibration, "K")["error"] == pytest.approx(2.0)


def test_a_position_the_room_emptied_is_unmeasured_rather_than_wrong_by_zero() -> None:
    calibration = call(
        "fantasy_calibrate_baselines",
        board=BOARD,
        picks=picks(101, 102, 103, 104, 108, 112),
    )

    kicker = baseline(calibration, "K")
    assert kicker["actual"] is None
    assert kicker["error"] is None


def test_a_deviation_carries_what_the_board_would_have_had_instead() -> None:
    log = call(
        "fantasy_build_deviation_log",
        board=BOARD,
        picks=picks(102, 101, 103, 105, 106, 104),
        team_id=OWNER,
    )

    (deviation,) = log["result"]
    assert deviation["taken"]["candidate"]["player_id"] == 102
    assert deviation["best_available"]["candidate"]["player_id"] == 101
    assert deviation["value_forgone"] == pytest.approx(40.0)


def test_a_pick_the_board_never_carried_costs_nothing_stated() -> None:
    log = call(
        "fantasy_build_deviation_log",
        board=BOARD,
        picks=picks(101, 102, 103, 999, 105, 106),
        team_id=OWNER,
    )

    (deviation,) = log["result"]
    assert deviation["taken"] is None
    assert deviation["value_forgone"] is None


QUARTERBACK, FLEX = 1, 7
"""Slot ids of the test's own, since the solve matches them and reads nothing
into them."""

ROSTERS = {
    10: [
        {
            "player_id": 11,
            "eligible_slots": [QUARTERBACK],
            "adjusted_points": 200.0,
            "raw_points": 220.0,
        },
        {
            "player_id": 12,
            "eligible_slots": [FLEX],
            "adjusted_points": 150.0,
            "raw_points": 160.0,
        },
        {
            "player_id": 13,
            "eligible_slots": [FLEX],
            "adjusted_points": 100.0,
            "raw_points": 110.0,
        },
    ],
    20: [
        {
            "player_id": 21,
            "eligible_slots": [QUARTERBACK],
            "adjusted_points": 190.0,
            "raw_points": 240.0,
        },
        {
            "player_id": 22,
            "eligible_slots": [FLEX],
            "adjusted_points": 160.0,
            "raw_points": 165.0,
        },
    ],
}


def test_a_roster_is_worth_its_lineup_and_its_discounted_bench_together() -> None:
    ranking = call(
        "fantasy_rank_rosters",
        rosters=ROSTERS,
        starting_slots={QUARTERBACK: 1, FLEX: 1},
    )

    leader = ranking["adjusted"][0]
    assert leader["team_id"] == 10
    assert leader["lineup"]["points"] == pytest.approx(
        350.0 + VACANT_SLOT_SHARE * 100.0
    )


def test_the_adjustment_flipping_the_order_reaches_the_model_as_the_finding() -> None:
    ranking = call(
        "fantasy_rank_rosters",
        rosters=ROSTERS,
        starting_slots={QUARTERBACK: 1, FLEX: 1},
    )

    assert ranking["adjusted"][0]["team_id"] == 10
    assert ranking["raw"][0]["team_id"] == 20
    assert {
        (found["team_id"], found["adjusted_place"], found["raw_place"])
        for found in ranking["disagreements"]
    } == {(10, 1, 2), (20, 2, 1)}
