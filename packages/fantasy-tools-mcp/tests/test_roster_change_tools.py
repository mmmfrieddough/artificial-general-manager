"""A pair the platform cannot process reads exactly like one it can.

What the engine's suite cannot see is which league facts reached it: the
injured reserve place ESPN carries beside the roster's own, the team holding a
player, and the projection for this week rather than the season one beside it.
Each of those, miscounted, answers with a pair that looks ordinary and a gain
that looks measured.
"""

from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import LATE_TEAM, connection, install, league_body, player
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER, BENCH_RUNNER = 101, 102, 103, 104
BENCH_RECEIVER, RESERVE_RUNNER = 105, 106
RIVAL_RECEIVER = 204
FREE_RUNNER = 302
"""A free agent every player on the roster already outscores."""

UPGRADE = 400
CLUBLESS = 401
WEEKS = 17


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


@pytest.fixture
def clubless_free_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    """A free agent ESPN lists under no NFL club, which it does for a player
    between teams."""
    entry = player(CLUBLESS, "RB", team_id=0, pro_team_id=0, season_points=10.0)
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, entry]
    )


@pytest.fixture
def upgrade_available(monkeypatch: pytest.MonkeyPatch) -> None:
    """A free agent worth more than anybody the roster starts."""
    entry = player(UPGRADE, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=400.0)
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, entry]
    )


def call(tool: str, league: dict[str, Any] | None = None, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection(league)).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_injured_reserve_place_is_not_one_the_roster_can_add_into() -> None:
    # ESPN's slot counts carry the injured reserve place among the rest.
    # Counted as a roster place, this roster reads as having one free and an
    # add with no drop reads as legal.
    checked = call("fantasy_validate_transaction", add=[FREE_RUNNER])

    assert checked["open_spots"] == 0
    assert checked["open_spots_after"] == -1
    assert not checked["legal"]
    assert checked["problems"] == [
        {
            "fault": "over_roster_limit",
            "player_id": None,
            "name": None,
            "position": None,
            "pro_team": None,
        }
    ]


@pytest.mark.usefixtures("configured")
def test_dropping_the_player_on_injured_reserve_frees_no_place() -> None:
    checked = call(
        "fantasy_validate_transaction", add=[FREE_RUNNER], drop=[RESERVE_RUNNER]
    )

    assert checked["open_spots_after"] == -1
    assert not checked["legal"]


@pytest.mark.usefixtures("configured")
def test_an_add_at_a_position_held_to_its_limit_needs_a_drop_there() -> None:
    # Three runners outside injured reserve against a limit of three. Counting
    # the one in reserve, the roster is already over and the runner-for-runner
    # pair reads as refused too.
    limited = league_body(position_limits={"2": 3})

    for_receiver = call(
        "fantasy_validate_transaction",
        limited,
        add=[FREE_RUNNER],
        drop=[BENCH_RECEIVER],
    )
    for_runner = call(
        "fantasy_validate_transaction", limited, add=[FREE_RUNNER], drop=[BENCH_RUNNER]
    )

    assert for_receiver["problems"] == [
        {
            "fault": "over_position_limit",
            "player_id": None,
            "name": None,
            "position": "RB",
            "pro_team": None,
        }
    ]
    assert for_runner["legal"]


@pytest.mark.usefixtures("configured")
def test_a_player_another_team_holds_is_read_as_theirs_rather_than_available() -> None:
    # ESPN's pool token says `ONTEAM` for a free agent in this league's own
    # bodies, so a holding read off the token alone offers this add as legal.
    checked = call(
        "fantasy_validate_transaction", add=[RIVAL_RECEIVER], drop=[BENCH_RECEIVER]
    )

    assert checked["problems"] == [
        {
            "fault": "unavailable",
            "player_id": RIVAL_RECEIVER,
            "name": "Player 204",
            "position": "WR",
            "pro_team": "DET",
        }
    ]


@pytest.mark.usefixtures("configured")
def test_the_quarterback_whose_game_has_started_cannot_be_dropped() -> None:
    # The kickoff comes from the NFL schedule this tool reads; no agent-facing
    # read publishes one, so a check fed from the agent's own reads could only
    # assume the pair was still fileable.
    checked = call(
        "fantasy_validate_transaction",
        add=[FREE_RUNNER],
        drop=[LOCKED_QUARTERBACK],
    )

    assert [
        (problem["fault"], problem["player_id"], problem["name"])
        for problem in checked["problems"]
    ] == [("locked", LOCKED_QUARTERBACK, "Player 101")]
    assert checked["deadline"]["locked"] == [
        {
            "player_id": LOCKED_QUARTERBACK,
            "name": "Player 101",
            "position": "QB",
            "pro_team": "KC",
        }
    ]


@pytest.mark.usefixtures("configured", "upgrade_available")
def test_a_pair_is_priced_on_this_week_and_on_the_whole_resulting_lineup() -> None:
    # The runner added displaces the one in the flex rather than the one he
    # replaces on the bench, and the season figure beside the weekly one would
    # make every total here seventeen times too large.
    report = call(
        "fantasy_simulate_roster_change",
        changes=[
            {
                "name": "upgrade the backfield",
                "add": [UPGRADE],
                "drop": [BENCH_RECEIVER],
            }
        ],
    )
    outcome = report["changes"][0]

    assert report["current"]["total_points"] == pytest.approx((300 + 200 + 150) / WEEKS)
    assert outcome["check"]["legal"]
    assert outcome["lineup"]["total_points"] == pytest.approx((300 + 400 + 200) / WEEKS)
    assert outcome["gain"] == pytest.approx((400 + 200 - 200 - 150) / WEEKS)
    assert "gain" not in outcome["lineup"]
    assert outcome["lineup"]["recommended_gain"] is not None
    assert outcome["check"]["open_spots_after"] == 0


@pytest.mark.usefixtures("configured")
def test_a_pair_that_changes_nothing_is_answered_rather_than_recommended() -> None:
    # Every free agent here is worth less than every player rostered, so this
    # spends an acquisition and leaves the lineup exactly as it was.
    report = call(
        "fantasy_simulate_roster_change",
        changes=[
            {"name": "churn the bench", "add": [FREE_RUNNER], "drop": [BENCH_RECEIVER]}
        ],
    )
    outcome = report["changes"][0]

    assert outcome["check"]["legal"]
    assert outcome["gain"] == pytest.approx(0.0)


@pytest.mark.usefixtures("configured")
def test_an_illegal_change_carries_its_problems_and_no_lineup() -> None:
    report = call(
        "fantasy_simulate_roster_change",
        changes=[{"name": "just add him", "add": [FREE_RUNNER]}],
    )
    outcome = report["changes"][0]

    assert not outcome["check"]["legal"]
    assert outcome["lineup"] is None
    assert outcome["gain"] is None
    assert [
        (seat["slot"], seat["player_id"], seat["name"], seat["position"])
        for seat in report["current"]["placements"]
    ] == [
        ("QB", LOCKED_QUARTERBACK, "Player 101", "QB"),
        ("RB", RUNNER, "Player 102", "RB"),
        ("FLEX", FLEX_RUNNER, "Player 103", "RB"),
    ]


@pytest.mark.usefixtures("configured")
def test_an_id_espn_does_not_know_is_refused_rather_than_left_out() -> None:
    # Answered without him, the pair reported on is a different pair: one drop
    # and no add, which fits where the real one does not.
    with pytest.raises(ToolError, match="knows no player"):
        call("fantasy_validate_transaction", add=[999999], drop=[BENCH_RECEIVER])


@pytest.mark.usefixtures("configured", "clubless_free_agent")
def test_a_free_agent_with_no_club_is_locked_by_nothing() -> None:
    # Read off the NFL schedule he is a club whose week is unpublished, which
    # caveats the deadline as an upper bound when nothing locks him at all.
    checked = call(
        "fantasy_validate_transaction", add=[CLUBLESS], drop=[BENCH_RECEIVER]
    )

    assert checked["legal"]
    assert checked["deadline"]["unscheduled"] == []


@pytest.mark.usefixtures("configured")
def test_a_change_that_adds_and_drops_nobody_is_refused() -> None:
    with pytest.raises(ToolError, match="adds and drops nobody"):
        call("fantasy_simulate_roster_change", changes=[{"name": "do nothing"}])
