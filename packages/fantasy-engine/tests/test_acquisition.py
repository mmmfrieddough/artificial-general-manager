"""The channel a league acquires through, and what spending it costs."""

import pytest
from fantasy_engine import (
    ClaimAllocation,
    WaiverOrderModel,
    budget_standing,
    resolve_claim_allocation,
    waiver_order,
)

OWNER, AHEAD, BEHIND = 2, 1, 3
ORDER = {AHEAD: 1, OWNER: 2, BEHIND: 3}


def test_the_budget_decides_the_allocation_wherever_a_claim_exists() -> None:
    assert (
        resolve_claim_allocation(has_waivers=True, uses_budget=True)
        is ClaimAllocation.BUDGET
    )
    assert (
        resolve_claim_allocation(has_waivers=True, uses_budget=False)
        is ClaimAllocation.PRIORITY
    )


def test_a_budget_beside_no_waivers_is_still_an_immediate_add() -> None:
    # The budget setting stays populated in a league that never bids, so
    # reading it first would price a bid nobody can make.
    assert (
        resolve_claim_allocation(has_waivers=False, uses_budget=True)
        is ClaimAllocation.IMMEDIATE
    )


def test_the_order_reads_first_to_last_whatever_the_ranks_arrive_in() -> None:
    order = waiver_order(
        {BEHIND: 3, OWNER: 2, AHEAD: 1},
        team_id=OWNER,
        model=WaiverOrderModel.ROLLING,
    )

    assert [position.team_id for position in order.positions] == [AHEAD, OWNER, BEHIND]
    assert order.rank == 2


def test_only_a_lower_rank_claims_before_the_owner() -> None:
    order = waiver_order(ORDER, team_id=OWNER, model=WaiverOrderModel.ROLLING)

    claiming = {position.team_id: position.claims_first for position in order.positions}
    assert claiming == {AHEAD: True, OWNER: False, BEHIND: False}


def test_a_rolling_claim_lands_the_owner_last_and_every_team_behind_passes() -> None:
    order = waiver_order(ORDER, team_id=OWNER, model=WaiverOrderModel.ROLLING)

    assert order.rank_after_claim == 3
    assert [
        position.team_id for position in order.positions if position.passed_by_claim
    ] == [BEHIND]


def test_a_reset_claim_lands_the_owner_last_too() -> None:
    # The weekly rebuild limits how long the place stays lost; it does not
    # spare the claimant the drop, which the run applies before his next claim.
    order = waiver_order(ORDER, team_id=OWNER, model=WaiverOrderModel.RESET)

    assert order.rank_after_claim == 3
    assert [
        position.team_id for position in order.positions if position.passed_by_claim
    ] == [BEHIND]


def test_a_claim_from_last_place_costs_nothing_under_the_rolling_model() -> None:
    order = waiver_order(ORDER, team_id=BEHIND, model=WaiverOrderModel.ROLLING)

    assert order.rank_after_claim == order.rank
    assert not any(position.passed_by_claim for position in order.positions)


def test_an_edited_order_is_read_by_comparison_rather_than_by_counting() -> None:
    # A commissioner can leave the order something other than one number per
    # team, and reading last off the team count would then name a rank nobody
    # holds.
    order = waiver_order(
        {AHEAD: 2, OWNER: 5, BEHIND: 9}, team_id=OWNER, model=WaiverOrderModel.ROLLING
    )

    assert order.rank_after_claim == 9
    assert [position.rank for position in order.positions] == [2, 5, 9]


def test_a_team_outside_the_order_is_refused() -> None:
    with pytest.raises(ValueError, match="holds no place"):
        waiver_order(ORDER, team_id=99, model=WaiverOrderModel.RESET)


def test_a_team_level_with_the_owner_is_passed_by_his_claim() -> None:
    # An edited order can leave two teams on one number. Neither claims before
    # the other now, but the claim puts the owner at the back and the other
    # above him, so reading this off a strict comparison undercounts what the
    # position costs.
    order = waiver_order(
        {AHEAD: 5, OWNER: 5, BEHIND: 9}, team_id=OWNER, model=WaiverOrderModel.ROLLING
    )

    passed = {
        position.team_id: position.passed_by_claim for position in order.positions
    }
    assert passed == {AHEAD: True, OWNER: False, BEHIND: True}


def test_the_owner_bids_against_what_his_outstanding_claims_have_promised() -> None:
    # Filing a claim reserves nothing, so the count alone offers money already
    # spoken for.
    standing = budget_standing(
        {OWNER: 10, AHEAD: 25}, budget=100, owner=OWNER, committed=7
    )

    assert [(row.team_id, row.spent, row.remaining) for row in standing] == [
        (AHEAD, 25, 75),
        (OWNER, 10, 83),
    ]


def test_nobody_else_s_outstanding_claims_are_counted() -> None:
    # A team is shown its own pending claims and no other team's, so every
    # other figure here is the most that team could bring.
    standing = budget_standing(
        {OWNER: 0, AHEAD: 0}, budget=100, owner=OWNER, committed=40
    )

    assert {row.team_id: row.remaining for row in standing} == {OWNER: 60, AHEAD: 100}


def test_a_budget_answer_about_a_team_outside_the_league_is_refused() -> None:
    with pytest.raises(ValueError, match="not among the teams counted"):
        budget_standing({AHEAD: 0}, budget=100, owner=OWNER, committed=0)
