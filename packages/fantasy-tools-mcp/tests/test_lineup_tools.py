"""Lineup facts that cross the boundary as text.

A kickoff and the instant it is read against arrive as strings carrying a
zone, and a lock read in the wrong one is invisible in the answer. What each
lineup is worth is the engine's suite; that the page stays a page and the
clock survives the boundary is here.
"""

from typing import Any

import anyio
from fantasy_tools_mcp import build_server
from mcp.types import CallToolResult

QB, RB1, RB2 = 1001, 1002, 1003
QB_SLOT, RB_SLOT, BENCH = 0, 2, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 1}

THURSDAY = "2026-09-10T20:15:00-04:00"
SUNDAY = "2026-09-13T13:00:00-04:00"
BEFORE_KICKOFF = "2026-09-09T12:00:00-04:00"
AFTER_KICKOFF = "2026-09-10T20:30:00-04:00"


def player(
    player_id: int, eligible: list[int], slot: int, kickoff: str
) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "eligible_slots": eligible,
        "slot": slot,
        "game": {"kickoff": kickoff},
    }


ROSTER = [
    player(QB, [QB_SLOT, BENCH], QB_SLOT, THURSDAY),
    player(RB1, [RB_SLOT, BENCH], RB_SLOT, SUNDAY),
    player(RB2, [RB_SLOT, BENCH], BENCH, SUNDAY),
]
CURRENT = [
    {"slot": QB_SLOT, "player_id": QB},
    {"slot": RB_SLOT, "player_id": RB1},
]


def call(tool: str, **arguments: Any) -> Any:
    server = build_server()
    result = anyio.run(
        server.call_tool,
        tool,
        {"players": ROSTER, "starting_slots": STARTING} | arguments,
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def test_a_page_arrives_with_the_total_beside_it() -> None:
    found = call("fantasy_enumerate_legal_lineups", now=BEFORE_KICKOFF, limit=1)

    assert found["total"] == 2
    assert len(found["lineups"]) == 1
    assert found["lineups"][0]["placements"][0] == {"slot": QB_SLOT, "player_id": QB}


def test_a_kickoff_read_as_text_still_locks_the_player() -> None:
    # Fifteen minutes after Thursday's kickoff in its own zone. Read as UTC,
    # the same instant falls hours before it, and the bench move the answer
    # approves is one the platform refuses.
    checked = call(
        "fantasy_validate_lineup_change", placements=CURRENT[1:], now=AFTER_KICKOFF
    )

    assert not checked["legal"]
    assert checked["problems"] == [{"fault": "locked", "player_id": QB, "slot": None}]
    assert checked["deadline"]["locked"] == [QB]
