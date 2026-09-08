"""The channel a league acquires through, and what its order costs to use."""

import pytest
from fantasy_engine import (
    ClaimAllocation,
    WaiverOrderModel,
    resolve_claim_allocation,
    waiver_order,
)

OWNER, AHEAD, BEHIND = 2, 1, 3
ORDER = {AHEAD: 1, OWNER: 2, BEHIND: 3}


def test_a_league_without_waivers_claims_nothing() -> None:
    assert (
        resolve_claim_allocation(acquisition_type="FREEAGENCY", uses_budget=False)
        is ClaimAllocation.IMMEDIATE
    )


def test_the_budget_flag_decides_the_allocation_under_either_waiver_type() -> None:
    # The two waiver types differ in when a player reaches waivers, which is not
    # what a claim between two teams is settled on.
    for waivers in ("WAIVERS_TRADITIONAL", "WAIVERS_CONTINUOUS"):
        assert (
            resolve_claim_allocation(acquisition_type=waivers, uses_budget=True)
            is ClaimAllocation.BUDGET
        )
        assert (
            resolve_claim_allocation(acquisition_type=waivers, uses_budget=False)
            is ClaimAllocation.PRIORITY
        )


def test_a_budget_beside_no_waivers_is_still_an_immediate_add() -> None:
    # ESPN leaves the budget populated under free agency, so a reader taking
    # the flag first would price a bid in a league that takes no bids.
    assert (
        resolve_claim_allocation(acquisition_type="FREEAGENCY", uses_budget=True)
        is ClaimAllocation.IMMEDIATE
    )


def test_an_acquisition_type_nothing_decodes_is_refused() -> None:
    with pytest.raises(ValueError, match="cannot be established"):
        resolve_claim_allocation(acquisition_type="WAIVERS_VICKREY", uses_budget=False)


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


def test_a_reset_claim_moves_nobody() -> None:
    # Position is not a resource here, so a displacement cost read off this
    # would be counting a price the league never charges.
    order = waiver_order(ORDER, team_id=OWNER, model=WaiverOrderModel.RESET)

    assert order.rank_after_claim is None
    assert not any(position.passed_by_claim for position in order.positions)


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
