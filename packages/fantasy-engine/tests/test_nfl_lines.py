"""A club's lines repaired wrongly still add up, so nothing later would show
that a player was drawn for the wrong team or left out of his own."""

import pytest
from fantasy_engine.nfl_lines import (
    lacking,
    leftover,
    recover,
    recover_kickers,
    typical_kicking,
    uneven,
    whole,
)
from fantasy_engine.nfl_model import Team

QB, BACK, END, KICKER, DEFENSE = 1, 2, 3, 4, -16001
CLUB: Team = {
    QB: {0: 30, 1: 20, 3: 220, 4: 1.5},
    BACK: {23: 25, 58: 6, 53: 5, 42: 40, 43: 0.25},
    END: {58: 22, 53: 15, 42: 180, 43: 1.25},
    KICKER: {84: 2},
    DEFENSE: {99: 2.5},
}


def without(*players: int) -> Team:
    return {p: line for p, line in CLUB.items() if p not in players}


@pytest.mark.parametrize(
    ("player", "missing"),
    [
        (DEFENSE, "no defense"),
        (QB, "no passer"),
        (BACK, "no runner"),
        (KICKER, "no kicker"),
    ],
)
def test_a_club_missing_anyone_it_needs_is_not_whole(player: int, missing: str) -> None:
    assert whole(CLUB)
    short = lacking(without(player))
    assert short is not None and missing in short
    assert not whole(without(player))


def test_a_club_whose_receivers_do_not_match_its_passers_lacks_nobody() -> None:
    assert not uneven(CLUB)
    assert uneven(without(END))
    assert lacking(without(END)) is None
    assert not whole(without(END))


def test_a_player_under_no_club_goes_where_only_his_line_fits() -> None:
    end = CLUB[END]
    other = {p + 10: line for p, line in CLUB.items() if p > 0}
    assert recover({7: without(END), 8: other}, {END: end}) == {END: 7}
    # Two clubs short of the same line, or two players with it, are a guess.
    assert recover({7: without(END), 8: without(END)}, {END: end}) == {}
    assert recover({7: without(END)}, {END: end, 9: end}) == {}
    assert recover({7: without(END)}, {END: {**end, 42: 181}}) == {}


def test_kickers_under_no_club_go_where_their_extra_points_fit() -> None:
    def club(touchdowns: float, *kicks: float) -> Team:
        return {QB: {4: touchdowns}, KICKER: dict(zip((84, 87), kicks))}

    clubs = {6: club(2, 2, 1.9), 7: club(3), 8: club(1.5)}
    many, few = {84: 1.5, 87: 2.9}, {84: 2.5, 87: 1.4}
    assert recover_kickers(clubs, {11: few, 12: many}) == {11: 8, 12: 7}
    # With one club short, the other kicker is left where he is.
    assert recover_kickers({6: clubs[6], 7: clubs[7]}, {11: few, 12: many}) == {12: 7}
    # Nobody goes to a club that has a kicker, and only kickers go anywhere.
    assert recover_kickers({6: clubs[6]}, {11: few}) == {}
    assert recover_kickers(clubs, {END: CLUB[END]}) == {}


def test_a_typical_kicking_line_averages_the_clubs_that_have_one() -> None:
    other = {**without(KICKER), KICKER: {84: 3, 87: 2}}
    line = typical_kicking([CLUB, other, without(KICKER)])
    assert line is not None
    assert (line[84], line[87], line.get(0, 0)) == (2.5, 1, 0)
    assert typical_kicking([without(KICKER)]) is None


def test_only_a_ruled_out_line_the_club_adds_up_without_is_left_over() -> None:
    out = {58: 3, 53: 2, 42: 20, 43: 0.1}
    assert leftover({**CLUB, 9: out}, [9]) == 9
    assert leftover({**CLUB, 9: out}, []) is None
    # His work has not been given to anyone yet, so the club needs his line.
    assert leftover(CLUB, [END]) is None
    # A club can be short of a kicker as well.
    assert leftover({**without(KICKER), 9: out}, [9]) == 9
