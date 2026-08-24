"""A board the agent would draft from that the calculation did not produce."""

from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

POOL = [
    {"player_id": 1, "position": "QB", "expected_points": 380.0, "draft_rank": 20},
    {"player_id": 2, "position": "QB", "expected_points": 300.0, "draft_rank": 60},
    {"player_id": 3, "position": "RB", "expected_points": 190.0, "draft_rank": 1},
    {"player_id": 4, "position": "RB", "expected_points": 180.0, "draft_rank": 40},
    {"player_id": 5, "position": "RB", "expected_points": 120.0, "draft_rank": None},
]


def build(**arguments: Any) -> Any:
    server = build_server()
    result = anyio.run(
        server.call_tool, "fantasy_build_draft_board", {"candidates": POOL} | arguments
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def test_the_board_is_ordered_by_value_above_replacement() -> None:
    # ESPN's rank has the running back first; the board does not, and passing
    # the rank through as an ordering is the failure this catches.
    board = build(teams=2, rounds=1, quarterback_slots=1, superflex_slots=0)

    assert [entry["candidate"]["player_id"] for entry in board["entries"]] == [
        1,
        3,
        4,
        2,
        5,
    ]
    assert board["baselines"] == {"QB": 300.0, "RB": 180.0}
    assert board["draft_depth"] == 2
    assert sorted(board["predicted_drafted"]) == [1, 3]


def test_a_second_startable_quarterback_is_refused_rather_than_ranked() -> None:
    # The board that would come out looks finished, with its quarterbacks far
    # too low.
    with pytest.raises(ToolError, match="quarterbacks"):
        build(teams=2, rounds=1, quarterback_slots=1, superflex_slots=1)
