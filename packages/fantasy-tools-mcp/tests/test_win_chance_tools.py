"""A win chance read off the wrong lineup, side, or game reads exactly like a right
one, and the agent would weigh a decision on it.

The service that plays the games is stood in for, so what is seen here is the
question it is asked and what becomes of its answer.
"""

from contextlib import suppress
from copy import deepcopy
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_state import lineup_runner
from fantasy_state.lineup_runner import Answer, Question
from fantasy_tools_mcp import build_server
from league_fixture import (
    BENCH,
    FLEX,
    LEAGUE_ID,
    OTHER_TEAM_ID,
    PERIOD,
    QB_SLOT,
    RB_SLOT,
    SEASON,
    TEAM_ID,
    connection,
    install,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

WEEKS = 17
"""Every weekly projection in the fixture is the season figure over this."""

CHANCE, SEARCH = "fantasy_calculate_win_chance", "fantasy_search_lineup"

COUNTED = {
    "win_chance": 0.41237,
    "error": 0.0017,
    "projected": [101.5, 110.25],
    "spread": 24.5,
    "polled_at": 1_800_000_000.0,
    "games": [
        {
            "home": "KC",
            "away": "OPP",
            "score": [7, 3],
            "clock": "Q2 4:10",
            "last_play": "A pass.",
            "teams": [1],
        }
    ],
    "held": {},
    "uneven": [],
    "uncovered": ["2pt conversions"],
    "pickups": [],
}


class Service:
    """Takes the question, and gives the answer or the failure it is set to."""

    def __init__(self) -> None:
        self.asked: Question | None = None
        self.result: dict[str, Any] = dict(COUNTED)
        self.failure: str | None = None

    def ask(self, question: Question, *, seconds: float) -> Answer:
        self.asked = question
        if self.failure:
            raise ValueError(self.failure)
        return Answer(10_000, self.result)


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Service:
    install(tmp_path, monkeypatch)
    found = Service()
    monkeypatch.setattr(lineup_runner, "ask", found.ask)
    return found


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection()).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def test_both_rosters_are_asked_about_as_they_stand(service: Service) -> None:
    report = call(CHANCE)

    asked = service.asked
    assert asked is not None
    assert (asked.season, asked.league_id, asked.period) == (SEASON, LEAGUE_ID, PERIOD)
    assert (asked.side.team_id, asked.opponent.team_id) == (TEAM_ID, OTHER_TEAM_ID)
    assert (asked.side.starters, asked.opponent.starters) == (None, None)
    spots = {spot.player_id: spot for spot in asked.side.roster}
    # The model lets a team start from injured reserve, and the quarterback has
    # kicked off.
    assert sorted(spots) == [101, 102, 103, 104, 105, 106]
    assert (spots[101].locked, spots[101].slots) == (True, (QB_SLOT,))
    assert (spots[104].locked, spots[104].slots) == (False, (RB_SLOT, FLEX))
    assert spots[104].projection == pytest.approx(100 / WEEKS)

    assert (report["win_chance"], report["error"]) == (0.4124, 0.0017)
    assert report["projected_points"] == 101.5
    assert report["opponent_projected_points"] == 110.25
    assert report["espn_win_probability"] == 0.48
    assert report["no_win_chance"] is None
    assert report["simulation"]["under_way"][0]["last_play"] == "A pass."
    assert report["simulation"]["uncovered"] == ["2pt conversions"]


def test_a_lineup_named_for_a_side_is_the_one_asked_about(service: Service) -> None:
    call(CHANCE, team_id=OTHER_TEAM_ID, opponent_starters=[101, 102, 106])

    asked = service.asked
    assert asked is not None
    assert (asked.side.team_id, asked.side.starters) == (OTHER_TEAM_ID, None)
    assert (asked.opponent.team_id, asked.opponent.starters) == (
        TEAM_ID,
        (101, 102, 106),
    )


def test_a_benched_player_named_after_his_kickoff_takes_a_seat(
    service: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    rosters = deepcopy(league_fixture.ROSTERS)
    for _, entry in rosters[TEAM_ID]:
        if entry["id"] == 104:
            entry["player"]["proTeamId"] = league_fixture.EARLY_TEAM
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)

    def slots(**named: Any) -> tuple[int, ...]:
        call(CHANCE, **named)
        assert service.asked is not None
        return {s.player_id: s.slots for s in service.asked.side.roster}[104]

    assert slots() == ()
    assert slots(starters=[101, 102, 104]) == (RB_SLOT, FLEX)


@pytest.mark.usefixtures("service")
def test_a_side_that_cannot_be_named_is_refused() -> None:
    with pytest.raises(ToolError, match="not on its roster"):
        call(CHANCE, starters=[101, 102, 201])
    with pytest.raises(ToolError, match="no opponent"):
        call(CHANCE, team_id=99)


def test_games_that_cannot_be_simulated_leave_the_points_lineup(
    service: Service,
) -> None:
    service.failure = "KC at OPP: no projections were recorded before its kickoff"

    report = call(CHANCE)
    assert report["win_chance"] is None and report["simulation"] is None
    assert report["no_win_chance"] == service.failure
    assert report["espn_win_probability"] == 0.48
    with pytest.raises(ToolError, match="no projections were recorded"):
        call(SEARCH)
    assert call("fantasy_optimize_current_lineup")["total_points"] > 0


def test_the_likeliest_lineup_is_set_beside_the_highest_projected(
    service: Service,
) -> None:
    service.result = COUNTED | {
        "tried": 6,
        "before": 1_800_000_000.0,
        "planned": {"starters": [102, 103], "benched": [104]},
        "likeliest": {
            "starters": [102, 104],
            "benched": [103],
            "win_chance": 0.43311,
            "gain": 0.02074,
            "error": 0.0021,
        },
    }

    found = call(SEARCH)

    asked = service.asked
    assert asked is not None and asked.search
    # Nobody is named, so later kickoffs are left open on both sides.
    assert (asked.side.starters, asked.opponent.starters) == (None, None)
    assert found["decided_before"] == "2027-01-15T08:00:00Z"
    # A search offers only lineups that can be set without a roster move.
    assert 106 not in {spot.player_id for spot in asked.side.roster}
    assert (found["win_chance"], found["likeliest_win_chance"]) == (0.4124, 0.4331)
    assert (found["gain"], found["gain_error"]) == (0.0207, 0.0021)
    assert found["expected"]["changes"] == []
    assert found["points_given_up"] == pytest.approx((150 - 100) / WEEKS)
    assert {
        (move["player_id"], move["from_slot"], move["to_slot"])
        for move in found["likeliest"]["changes"]
    } == {(103, "FLEX", None), (104, None, "FLEX")}


def test_a_pickup_the_chance_rests_on_is_named(service: Service) -> None:
    service.result = COUNTED | {
        "pickups": [
            {
                "team": TEAM_ID,
                "player": 201,
                "dropped": [103],
                "reserve": False,
                "before": 1_800_000_000.0,
                "share": 0.31,
            }
        ]
    }

    (pickup,) = call(CHANCE)["pickups"]
    assert (pickup["player_id"], pickup["team_id"]) == (201, TEAM_ID)
    assert pickup["name"] and pickup["share"] == 0.31
    assert [one["player_id"] for one in pickup["dropped"]] == [103]


def test_a_search_offers_nobody_espn_rules_out(
    service: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    rosters = deepcopy(league_fixture.ROSTERS)
    for slot, entry in rosters[TEAM_ID]:
        if slot == BENCH:
            entry["player"]["injuryStatus"] = "INJURY_RESERVE"
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)
    service.failure = "only the question matters here"

    def ruled_out(tool: str) -> bool:
        with suppress(ToolError):
            call(tool)
        assert service.asked is not None
        return {s.player_id: s.ruled_out for s in service.asked.side.roster}[104]

    assert ruled_out(SEARCH)
    # The page lets a player his club has practicing start for the chance he plays.
    assert not ruled_out(CHANCE)
