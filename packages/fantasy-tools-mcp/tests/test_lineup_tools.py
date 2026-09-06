"""Lineup facts that cross the boundary as text.

A kickoff and the instant it is read against arrive as strings carrying a
zone, and a lock read an hour off in either direction is invisible in the
answer. What each lineup is worth is the engine's suite; that the page stays a
page and the clock survives the boundary is here.
"""

from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

QB, RB1, RB2, RB3, WR1, WR2, WR3, TE, K, DST = range(1001, 1011)
QB_SLOT, RB_SLOT, WR_SLOT, TE_SLOT, DST_SLOT, K_SLOT, FLEX, BENCH = (
    0,
    2,
    4,
    6,
    16,
    17,
    23,
    20,
)
STARTING = {
    QB_SLOT: 1,
    RB_SLOT: 2,
    WR_SLOT: 2,
    TE_SLOT: 1,
    DST_SLOT: 1,
    K_SLOT: 1,
    FLEX: 1,
}

THURSDAY = "2026-09-10T20:15:00-04:00"
SUNDAY = "2026-09-13T13:00:00-04:00"
BEFORE_KICKOFF = "2026-09-09T12:00:00-04:00"
FRIDAY = "2026-09-11T12:00:00-04:00"


def player(
    player_id: int, eligible: list[int], slot: int, kickoff: str = SUNDAY
) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "eligible_slots": eligible,
        "slot": slot,
        "game": {"kickoff": kickoff},
    }


ROSTER = [
    player(QB, [0, 7, 20, 21], QB_SLOT, THURSDAY),
    player(RB1, [2, 3, 7, 23, 20, 21], RB_SLOT),
    player(RB2, [2, 3, 7, 23, 20, 21], RB_SLOT),
    player(RB3, [2, 3, 7, 23, 20, 21], BENCH),
    player(WR1, [3, 4, 5, 7, 23, 20, 21], WR_SLOT),
    player(WR2, [3, 4, 5, 7, 23, 20, 21], WR_SLOT),
    player(WR3, [3, 4, 5, 7, 23, 20, 21], FLEX),
    player(TE, [5, 6, 7, 23, 20, 21], TE_SLOT),
    player(K, [17, 20, 21], K_SLOT),
    player(DST, [16, 20, 21], DST_SLOT),
]
CURRENT = [
    {"slot": entry["slot"], "player_id": entry["player_id"]}
    for entry in ROSTER
    if entry["slot"] != BENCH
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
    found = call("fantasy_enumerate_legal_lineups", now=BEFORE_KICKOFF, limit=2)

    assert found["total"] == 18
    assert len(found["lineups"]) == 2
    assert found["lineups"][0]["placements"][0] == {"slot": QB_SLOT, "player_id": QB}


def test_a_page_past_the_ceiling_is_refused() -> None:
    with pytest.raises(ToolError, match="less than or equal to 50"):
        call("fantasy_enumerate_legal_lineups", now=BEFORE_KICKOFF, limit=51)


def test_a_kickoff_read_as_text_still_locks_the_player() -> None:
    # Thursday's kickoff has passed by Friday noon in its own zone. Read in
    # the wrong one, the quarterback is still movable and the bench move the
    # answer approves is one the platform refuses.
    checked = call("fantasy_validate_lineup_change", placements=CURRENT[1:], now=FRIDAY)

    assert not checked["legal"]
    assert checked["problems"] == [{"fault": "locked", "player_id": QB, "slot": None}]
    assert checked["deadline"]["locked"] == [QB]
