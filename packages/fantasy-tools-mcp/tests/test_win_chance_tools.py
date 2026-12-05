"""A win chance read off the wrong lineup, game, or centre reads exactly like a
right one, and the agent would weigh a decision on it."""

import math
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_engine.surprise import SMALLEST_SCALED_PROJECTION
from fantasy_tools_mcp import build_server
from league_fixture import (
    OTHER_TEAM_ID,
    PERIOD,
    TEAM_ID,
    connection,
    games_feed,
    install,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

WEEKS = 17
"""Every weekly projection in the fixture is the season figure over this."""

TOOL = "fantasy_calculate_win_chance"


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(**arguments: Any) -> Any:
    server = build_server(connection(), games_feed())
    result = anyio.run(server.call_tool, TOOL, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def variance(per_point: float, season_points: float, share_left: float = 1.0) -> float:
    return per_point * season_points / WEEKS * share_left


@pytest.mark.usefixtures("configured")
def test_the_chance_is_centred_on_espn_s_live_projection_and_set_beside_espn_s() -> (
    None
):
    report = call()

    assert (report["team_id"], report["opponent_team_id"]) == (TEAM_ID, OTHER_TEAM_ID)
    assert (report["matchup_period"], report["week"]) == (PERIOD, PERIOD)
    assert report["espn_win_probability"] == 0.48
    assert report["formula_version"] == "win-chance/1"
    assert report["unresolved"] == []
    # The quarterback's game is half played, the rest are still to kick off,
    # and the other side starts a quarterback with his own receiver.
    quarterback, receiver = variance(3.37, 290.0), variance(4.73, 185.0)
    spread = math.sqrt(
        variance(3.37, 300.0, share_left=0.5)
        + variance(4.23, 200.0)
        + variance(4.23, 150.0)
        + quarterback
        + variance(4.23, 195.0)
        + receiver
        + 2 * 0.38 * math.sqrt(quarterback * receiver)
    )
    assert report["spread"] == pytest.approx(spread)
    assert report["win_chance"] == pytest.approx(
        0.5 * math.erfc(-(38.2 - 39.4) / spread / math.sqrt(2))
    )


@pytest.mark.usefixtures("configured")
def test_the_other_side_of_the_matchup_reads_as_the_complement() -> None:
    mine, theirs = call(), call(team_id=OTHER_TEAM_ID)

    assert theirs["espn_win_probability"] == 0.52
    assert mine["win_chance"] + theirs["win_chance"] == pytest.approx(1.0)


@pytest.mark.usefixtures("configured")
def test_a_starter_espn_publishes_no_projection_for_withholds_the_chance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Counting him as zero would read as a side projected to score less.
    for _, entry in league_fixture.ROSTERS[OTHER_TEAM_ID]:
        if entry["id"] == 202:
            season = [
                line for line in entry["player"]["stats"] if not line["statSplitTypeId"]
            ]
            monkeypatch.setitem(entry["player"], "stats", season)

    report = call()

    assert report["unresolved"] == [202]
    assert (report["win_chance"], report["spread"]) == (None, None)
    assert report["espn_win_probability"] == 0.48


@pytest.mark.usefixtures("configured")
def test_a_starter_ruled_out_needs_no_projection_and_adds_no_spread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # ESPN withdraws the projection of a player it rules out.
    before = call()["spread"]
    for _, entry in league_fixture.ROSTERS[OTHER_TEAM_ID]:
        if entry["id"] == 202:
            season = [
                line for line in entry["player"]["stats"] if not line["statSplitTypeId"]
            ]
            monkeypatch.setitem(entry["player"], "stats", season)
            monkeypatch.setitem(entry["player"], "injuryStatus", "OUT")

    report = call()

    assert report["unresolved"] == []
    assert report["spread"] ** 2 == pytest.approx(before**2 - variance(4.23, 195.0))


@pytest.mark.usefixtures("configured")
def test_a_team_with_no_opponent_this_week_is_refused() -> None:
    with pytest.raises(ToolError):
        call(team_id=99)


@pytest.mark.usefixtures("configured")
def test_a_lineup_named_for_a_side_is_the_one_calculated() -> None:
    # The bench receiver takes the starter's place beside the same
    # quarterback, so the spread and the pull between them both shrink, and
    # both sides are centred on their own sums rather than on ESPN's
    # projections of the lineups as set.
    set_lineup = call()
    named = call(opponent_starters=[201, 202, 204])

    quarterback = variance(3.37, 290.0)
    # A projection this small is scaled up to the floor a spread is read at.
    starter, bench = variance(4.73, 185.0), 4.73 * SMALLEST_SCALED_PROJECTION
    assert named["spread"] ** 2 == pytest.approx(
        set_lineup["spread"] ** 2
        - starter
        - 2 * 0.38 * math.sqrt(quarterback * starter)
        + bench
        + 2 * 0.38 * math.sqrt(quarterback * bench)
    )
    assert named["opponent_projected_points"] == pytest.approx((290 + 195 + 20) / WEEKS)
    assert named["projected_points"] == pytest.approx((300 / 2 + 200 + 150) / WEEKS)
    assert named["espn_win_probability"] == set_lineup["espn_win_probability"]


@pytest.mark.usefixtures("configured")
def test_a_named_starter_the_side_does_not_hold_is_refused() -> None:
    with pytest.raises(ToolError, match="not on its roster"):
        call(starters=[101, 102, 201])
