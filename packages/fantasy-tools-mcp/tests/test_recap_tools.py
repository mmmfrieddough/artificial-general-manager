"""What the board and the rankings would report from a pool they never saw whole.

The pool these read is larger than one tool result, so the failure being kept
out is a board priced against the best player a slice happened to carry, and a
ranking that counts a bench nobody starts.
"""

from datetime import timedelta
from pathlib import Path
from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import (
    OTHER_TEAM_ID,
    PLAYED,
    TEAM_ID,
    connection,
    install,
    league_body,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection()).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_board_ranks_by_value_above_replacement_not_by_espn_s_order() -> None:
    # ESPN's draft rank puts a running back first. The board does not, and
    # passing that ordering through is the failure this catches.
    board = call("fantasy_build_draft_board")

    ordered = board["player_ids"]
    assert ordered.index(101) < ordered.index(102)
    assert board["rank_type"] == "STANDARD"
    assert board["pool_size"] == 17
    assert board["draft_depth"] == 10


@pytest.mark.usefixtures("configured")
def test_only_the_scoring_seats_are_filled_from_a_roster() -> None:
    # This league starts three. Team 1 fields three runners for one RB seat
    # and one flex, so its fourth-best scores nothing however good he is. With
    # the bench among the seats every rostered player starts, and the figure
    # this reports is the roster's sum rather than the lineup's. The league is
    # on week 4 and ends at 17, and both teams' starters have a bye in that
    # stretch, so each starts in 13 weeks.
    lineups = {
        team["team_id"]: team["lineup"] for team in call("fantasy_rank_rosters")["raw"]
    }

    assert len(lineups[TEAM_ID]["starters"]) == 3
    assert lineups[TEAM_ID]["starters"][0] == {
        "player_id": 101,
        "name": "Player 101",
        "position": "QB",
        "pro_team": "KC",
        "weeks": 13,
        "points": pytest.approx(13 * 300.0 / 17),
    }
    assert lineups[TEAM_ID]["starting_points"] == pytest.approx(13 * 650.0 / 17)
    assert lineups[OTHER_TEAM_ID]["starting_points"] == pytest.approx(13 * 670.0 / 17)


@pytest.mark.usefixtures("configured")
def test_the_adjusted_ranking_discounts_what_the_raw_one_does_not() -> None:
    # Both rankings reading the same figures is the shape that makes the pair
    # meaningless while still looking like two answers.
    ranking = call("fantasy_rank_rosters")

    raw = {team["team_id"]: team["lineup"]["points"] for team in ranking["raw"]}
    adjusted = {
        team["team_id"]: team["lineup"]["points"] for team in ranking["adjusted"]
    }
    assert adjusted[TEAM_ID] < raw[TEAM_ID]


@pytest.mark.usefixtures("configured")
def test_the_baselines_are_repriced_from_the_players_the_room_left() -> None:
    errors = call("fantasy_calibrate_baselines")

    assert {line["position"] for line in errors["result"]}
    assert all("error" in line for line in errors["result"])


@pytest.mark.usefixtures("configured")
def test_the_deviation_log_answers_for_the_installation_s_own_team() -> None:
    log = call("fantasy_build_deviation_log")

    first = log["result"][0]
    taken, best = first["taken"], first["best_available"]
    assert (taken["player_id"], taken["name"], taken["position"]) == (
        102,
        "Player 102",
        "RB",
    )
    assert (best["player_id"], best["name"], best["position"], best["pro_team"]) == (
        101,
        "Player 101",
        "QB",
        "KC",
    )


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    "tool", ["fantasy_calibrate_baselines", "fantasy_build_deviation_log"]
)
def test_the_board_is_refused_once_a_game_has_kicked_off_since_the_draft(
    tool: str,
) -> None:
    # The season projection then leaves out the weeks behind it, so a board
    # rebuilt from it is one the draft never used.
    drafted_earlier = league_body()
    drafted_earlier["settings"]["draftSettings"]["date"] = int(
        (PLAYED - timedelta(days=1)).timestamp() * 1000
    )

    with pytest.raises(ToolError, match="kicked off since the draft"):
        anyio.run(build_server(connection(drafted_earlier)).call_tool, tool, {})
