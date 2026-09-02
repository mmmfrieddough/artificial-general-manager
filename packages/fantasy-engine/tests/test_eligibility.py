"""A wrong placement reads exactly like a right one: the lineup ESPN rejects on
submission and the legal one nobody offered both come back looking ordinary.
"""

import pytest
from fantasy_engine import build_slot_graph

QB, RB, WR, TE, K, DST, TWO_WAY_WR = 1001, 1002, 1003, 1004, 1005, 1006, 1007
"""Player ids, in a range no slot id reaches, so neither can pass for the other."""

QB_SLOT, RB_SLOT, WR_SLOT, TE_SLOT, SUPERFLEX, DST_SLOT, FLEX = 0, 2, 4, 6, 7, 16, 23
UNDECODED_DEFENSIVE_SLOT = 14

ELIGIBILITY = {
    # Slots as one live pool read carried them: a player per position, plus the
    # two-way player with defensive slots on top of his own. ESPN sorts neither
    # these nor the league's slot counts below.
    WR: (5, 3, 4, 23, 7, 20, 21),
    QB: (7, 0, 20, 21),
    TWO_WAY_WR: (3, 4, 5, 7, 12, 14, 15, 20, 21, 23),
    DST: (16, 20, 21),
    RB: (2, 3, 7, 23, 20, 21),
    K: (17, 20, 21),
    TE: (6, 5, 7, 20, 21, 23),
}

STANDARD = {QB_SLOT: 1, RB_SLOT: 2, WR_SLOT: 2, TE_SLOT: 1, FLEX: 1, DST_SLOT: 1}


def test_the_superflex_slot_starts_a_quarterback_and_the_flex_slot_does_not() -> None:
    graph = build_slot_graph(ELIGIBILITY, starting_slots={**STANDARD, SUPERFLEX: 1})

    assert graph.slots_by_player[QB] == (QB_SLOT, SUPERFLEX)
    assert graph.slots_by_player[WR] == (WR_SLOT, SUPERFLEX, FLEX)


def test_a_slot_the_league_carries_no_seats_for_places_nobody() -> None:
    # ESPN sends every slot the game defines, so a league that fields no flex
    # still arrives carrying the slot at zero.
    graph = build_slot_graph(ELIGIBILITY, starting_slots={**STANDARD, FLEX: 0})

    assert FLEX not in graph.seats
    assert graph.slots_by_player[RB] == (RB_SLOT,)


def test_a_player_the_lineup_can_only_bench_holds_a_place_in_the_graph() -> None:
    graph = build_slot_graph(ELIGIBILITY, starting_slots=STANDARD)

    assert graph.slots_by_player[K] == ()


def test_an_eligibility_espn_granted_places_a_player_his_position_would_not() -> None:
    graph = build_slot_graph(
        ELIGIBILITY, starting_slots={**STANDARD, UNDECODED_DEFENSIVE_SLOT: 1}
    )

    assert UNDECODED_DEFENSIVE_SLOT in graph.slots_by_player[TWO_WAY_WR]
    assert UNDECODED_DEFENSIVE_SLOT not in graph.slots_by_player[WR]


def test_a_lineup_with_no_starting_slot_is_refused() -> None:
    with pytest.raises(ValueError, match="no starting slot"):
        build_slot_graph(ELIGIBILITY, starting_slots={})

    with pytest.raises(ValueError, match="no starting slot"):
        build_slot_graph(ELIGIBILITY, starting_slots={QB_SLOT: 0, FLEX: 0})
