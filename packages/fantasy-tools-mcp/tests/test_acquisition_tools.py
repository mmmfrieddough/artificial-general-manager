"""An acquisition answered in the wrong currency reads like an ordinary answer.

What the engine's suite cannot see is which league facts reached it: the
acquisition type that alone says whether a claim exists, the budget ESPN leaves
populated in a league that takes no bids, the waiver order carried on the teams
rather than beside the settings, the injured reserve place held outside the
roster's own, and the bid a filed claim commits without ESPN counting it.
"""

from datetime import timedelta
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import (
    OTHER_TEAM_ID,
    TEAM_ID,
    claim,
    connection,
    install,
    league_body,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

BUDGET = 100
"""What every team in the fixture league starts the season with."""

FREE_QUARTERBACK, FREE_RUNNER = 300, 302

PRIORITY = "fantasy_calculate_waiver_priority_context"
FAB = "fantasy_calculate_fab_context"


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def call(tool: str, league: dict[str, Any] | None = None, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection(league)).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def place(order: list[Any], team_id: int) -> Any:
    return next(row for row in order if row["team_id"] == team_id)


def budget(context: Any, team_id: int) -> Any:
    return next(row for row in context["teams"] if row["team_id"] == team_id)


def rolling() -> dict[str, Any]:
    return league_body(acquisition={"waiverOrderReset": False})


def on_budget() -> dict[str, Any]:
    return league_body(acquisition={"isUsingAcquisitionBudget": True})


@pytest.fixture
def owner_claims_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(league_fixture, "WAIVER_RANKS", {TEAM_ID: 1, OTHER_TEAM_ID: 2})


@pytest.fixture
def a_rival_place_stands_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """A team a player short of a full roster, beside one carrying a full
    roster and a player on reserve outside it."""
    rosters = dict(league_fixture.ROSTERS)
    rosters[OTHER_TEAM_ID] = rosters[OTHER_TEAM_ID][:-1]
    monkeypatch.setattr(league_fixture, "ROSTERS", rosters)


@pytest.fixture
def rival_has_spent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(league_fixture, "BUDGET_SPENT", {TEAM_ID: 0, OTHER_TEAM_ID: 15})


@pytest.fixture
def claims_filed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A claim of the owner's still waiting on a run, and one the league ran."""
    monkeypatch.setattr(
        league_fixture,
        "PENDING",
        [
            claim(
                "pending-1",
                team_id=TEAM_ID,
                bid=7,
                add=FREE_QUARTERBACK,
                status="PENDING",
            )
        ],
    )
    monkeypatch.setattr(
        league_fixture,
        "HISTORY",
        [
            claim(
                "history-1",
                team_id=OTHER_TEAM_ID,
                bid=15,
                add=FREE_RUNNER,
                status="EXECUTED",
                filed=league_fixture.FILED - timedelta(days=3),
            )
        ],
    )


@pytest.mark.usefixtures("configured")
def test_the_order_is_read_off_the_teams_rather_than_off_the_standings() -> None:
    # ESPN carries the waiver rank beside the playoff seed on the same team,
    # and the fixture's two disagree; a tool reading the seat next to it would
    # report an order that looks entirely ordinary.
    context = call(PRIORITY)

    assert context["rank"] == 2
    assert [row["rank"] for row in context["order"]] == [1, 2]
    assert place(context["order"], OTHER_TEAM_ID)["claims_first"]
    assert not place(context["order"], TEAM_ID)["claims_first"]


@pytest.mark.usefixtures("configured", "owner_claims_first")
def test_the_reset_model_lands_the_owner_last_as_well() -> None:
    context = call(PRIORITY)

    assert context["order_model"] == "reset"
    assert context["rank"] == 1
    assert context["rank_after_claim"] == 2
    assert place(context["order"], OTHER_TEAM_ID)["passed_by_claim"]


@pytest.mark.usefixtures("configured", "owner_claims_first")
def test_the_rolling_model_lands_the_owner_last_and_names_who_passes() -> None:
    context = call(PRIORITY, rolling())

    assert context["order_model"] == "rolling"
    assert context["rank"] == 1
    assert context["rank_after_claim"] == 2
    assert place(context["order"], OTHER_TEAM_ID)["passed_by_claim"]


@pytest.mark.usefixtures("configured", "a_rival_place_stands_empty")
def test_injured_reserve_is_a_place_outside_the_roster_and_a_player_outside_it() -> (
    None
):
    # One team fills every place and holds a player on reserve besides; the
    # other has let one go. Counting the reserve place puts both a place up,
    # counting the player in it puts the full roster a place down, and reading
    # the subtraction backwards puts the empty place the wrong way.
    context = call(PRIORITY)

    assert place(context["order"], TEAM_ID)["open_roster_spots"] == 0
    assert place(context["order"], OTHER_TEAM_ID)["open_roster_spots"] == 1


@pytest.mark.usefixtures("configured")
def test_a_league_that_takes_bids_is_refused_an_order_it_does_not_settle_on() -> None:
    with pytest.raises(ToolError, match="settles a claim on budget"):
        call(PRIORITY, on_budget())


@pytest.mark.usefixtures("configured")
def test_a_league_that_orders_its_claims_is_refused_a_budget_it_does_not_spend() -> (
    None
):
    with pytest.raises(ToolError, match="settles a claim on priority"):
        call(FAB)


@pytest.mark.usefixtures("configured")
def test_free_agency_answers_neither_though_the_budget_stays_populated() -> None:
    # ESPN leaves the budget and the whole waiver block populated under free
    # agency, so a tool reading the budget flag first would price a bid in a
    # league that takes none.
    outright = league_body(
        acquisition={
            "acquisitionType": "FREEAGENCY",
            "isUsingAcquisitionBudget": True,
        }
    )

    for tool in (PRIORITY, FAB):
        with pytest.raises(ToolError, match="runs no waivers"):
            call(tool, outright)


@pytest.mark.usefixtures("configured")
def test_an_acquisition_type_nothing_decodes_is_refused_rather_than_guessed() -> None:
    with pytest.raises(ToolError, match="cannot be established"):
        call(PRIORITY, league_body(acquisition={"acquisitionType": "WAIVERS_UNKNOWN"}))


@pytest.mark.usefixtures("configured")
def test_the_budget_answer_carries_every_team_and_the_bounds_a_bid_has() -> None:
    context = call(FAB, on_budget())

    assert context["budget"] == BUDGET
    assert context["minimum_bid"] == 0
    assert [row["team_id"] for row in context["teams"]] == [TEAM_ID, OTHER_TEAM_ID]
    assert context["bids"] == []


@pytest.mark.usefixtures("configured", "claims_filed")
def test_a_filed_claim_commits_budget_espn_has_not_counted_yet() -> None:
    # Nothing is held against the budget when a claim is filed, so a remaining
    # figure read off ESPN's own counter would offer money already promised.
    context = call(FAB, on_budget())

    assert context["committed"] == 7
    own = budget(context, TEAM_ID)
    assert own["spent"] == 0
    assert own["remaining"] == BUDGET - 7


@pytest.mark.usefixtures("configured", "claims_filed", "rival_has_spent")
def test_another_team_is_counted_on_its_spend_alone() -> None:
    # ESPN shows a team its own pending claims and no other team's, so what a
    # rival has committed cannot be counted and its remaining is a ceiling.
    context = call(FAB, on_budget())

    rival = budget(context, OTHER_TEAM_ID)
    assert rival["spent"] == 15
    assert rival["remaining"] == BUDGET - 15


@pytest.mark.usefixtures("configured", "claims_filed")
def test_both_transaction_views_reach_the_bids_newest_first() -> None:
    # A pending claim is visible only to the team that filed it and an executed
    # one to everybody, so reading either view alone loses half the evidence.
    context = call(FAB, on_budget())

    assert [row["transaction_id"] for row in context["bids"]] == [
        "pending-1",
        "history-1",
    ]
    assert [row["bid"] for row in context["bids"]] == [7, 15]
    assert context["bids"][0]["adds"] == [
        {
            "player_id": FREE_QUARTERBACK,
            "name": f"Player {FREE_QUARTERBACK}",
            "position": "QB",
            "pro_team": "DET",
        }
    ]
    assert context["bids"][1]["status"] == "EXECUTED"
    assert context["bids_seen"] == 2


@pytest.mark.usefixtures("configured", "claims_filed")
def test_a_claim_in_both_views_is_one_bid_rather_than_two(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # An outstanding claim sits in the history view as well as the pending one,
    # so a market read off the two concatenated counts every live bid twice.
    monkeypatch.setattr(
        league_fixture, "HISTORY", [*league_fixture.PENDING, *league_fixture.HISTORY]
    )

    context = call(FAB, on_budget())

    assert [row["transaction_id"] for row in context["bids"]] == [
        "pending-1",
        "history-1",
    ]
    assert context["bids_seen"] == 2


@pytest.mark.usefixtures("configured", "claims_filed")
def test_a_resolved_claim_keeps_its_bid_and_takes_the_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Processing writes a second record rather than advancing the first, and a
    # cancellation writes one carrying no bid. Read as claims of their own they
    # are a doubled comparable and a bid of nothing that nobody made.
    monkeypatch.setattr(
        league_fixture,
        "HISTORY",
        [
            claim(
                "history-1",
                team_id=OTHER_TEAM_ID,
                bid=15,
                add=FREE_RUNNER,
                status="PENDING",
            ),
            claim(
                "mirror-1",
                team_id=OTHER_TEAM_ID,
                bid=0,
                add=FREE_RUNNER,
                status="EXECUTED",
                resolves="history-1",
            ),
        ],
    )

    context = call(FAB, on_budget())

    resolved = next(
        row for row in context["bids"] if row["transaction_id"] == "history-1"
    )
    assert resolved["bid"] == 15
    assert resolved["status"] == "EXECUTED"
    assert context["bids_seen"] == 2


@pytest.mark.usefixtures("configured")
def test_a_claim_on_a_player_espn_no_longer_lists_is_still_a_bid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A season's history outlives the pool, and refusing the whole answer over
    # one old claim loses every comparable beside it.
    gone = 999999
    monkeypatch.setattr(
        league_fixture,
        "HISTORY",
        [
            claim(
                "history-1", team_id=OTHER_TEAM_ID, bid=15, add=gone, status="EXECUTED"
            )
        ],
    )

    (bid,) = call(FAB, on_budget())["bids"]

    assert bid["adds"] == [
        {"player_id": gone, "name": None, "position": None, "pro_team": None}
    ]
