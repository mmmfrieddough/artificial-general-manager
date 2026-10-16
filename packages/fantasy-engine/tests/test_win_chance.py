"""How likely a side is to finish ahead, from the spread around ESPN's projections."""

import math
from statistics import NormalDist

import pytest
from fantasy_engine import (
    Position,
    Starter,
    projected_points,
    typical_miss,
    win_chance,
)

KC, LV, BUF = 12, 13, 2


def test_an_even_matchup_is_a_coin_flip() -> None:
    receiver = Starter(Position.WR, 16.0)

    chance = win_chance([receiver], [receiver], side_points=16.0, opponent_points=16.0)

    assert chance.chance == pytest.approx(0.5)
    assert chance.spread == pytest.approx(math.sqrt(2 * 4.73 * 16.0))


def test_the_margin_is_read_against_both_sides_spreads_together() -> None:
    side = [Starter(Position.QB, 20.0), Starter(Position.RB, 14.0)]
    opponent = [Starter(Position.WR, 12.0), Starter(Position.TE, 9.0)]

    chance = win_chance(side, opponent, side_points=34.0, opponent_points=21.0)

    spread = math.sqrt(4.73 * 12.0 + 4.53 * 9.0 + 3.37 * 20.0 + 4.23 * 14.0)
    assert chance.margin == pytest.approx(13.0)
    assert chance.spread == pytest.approx(spread)
    assert chance.chance == pytest.approx(NormalDist().cdf(13.0 / spread))


def test_the_centre_is_the_points_given_rather_than_the_starters_projections() -> None:
    receiver = Starter(Position.WR, 16.0)

    chance = win_chance([receiver], [receiver], side_points=30.0, opponent_points=10.0)

    assert chance.margin == pytest.approx(20.0)
    assert chance.chance > 0.85


def test_a_matchup_with_every_game_played_is_decided() -> None:
    finished = Starter(Position.WR, 16.0, points=9.0, share_left=0.0)

    ahead = win_chance([finished], [finished], side_points=9.1, opponent_points=9.0)
    behind = win_chance([finished], [finished], side_points=9.0, opponent_points=9.1)

    assert (ahead.spread, ahead.chance) == (0.0, 1.0)
    assert behind.chance == 0.0


def test_a_tie_with_nothing_left_to_play_is_not_a_win() -> None:
    finished = Starter(Position.WR, 16.0, share_left=0.0)

    assert (
        win_chance([finished], [finished], side_points=0.0, opponent_points=0.0).chance
        == 0.0
    )


def test_a_starter_in_play_carries_the_spread_of_what_is_left_of_his_game() -> None:
    quarter_left = Starter(Position.WR, 16.0, points=12.0, share_left=0.25)

    chance = win_chance(
        [quarter_left],
        [],
        side_points=projected_points([quarter_left]),
        opponent_points=0,
    )

    assert chance.spread == pytest.approx(typical_miss(Position.WR, 16.0) / 2)


def test_a_starter_ruled_out_mid_game_adds_no_spread_and_no_more_points() -> None:
    ruled_out = Starter(Position.RB, 19.4, points=1.7, share_left=0.6, ruled_out=True)

    assert projected_points([ruled_out]) == pytest.approx(1.7)
    assert win_chance([ruled_out], [], side_points=1.7, opponent_points=0).spread == 0


def test_a_lineup_projects_its_points_so_far_and_the_rest_of_each_game() -> None:
    starters = [
        Starter(Position.WR, 16.0, points=10.0, share_left=0.5),
        Starter(Position.RB, 12.0),
        Starter(Position.TE, 8.0, points=11.0, share_left=0.0),
    ]

    assert projected_points(starters) == pytest.approx(10.0 + 8.0 + 12.0 + 11.0)


def test_a_dst_counts_only_the_played_share_of_its_points_so_far() -> None:
    # It starts on the full points-allowed tier and gives points back as the
    # opponent scores, so its early figure is mostly not yet earned.
    defence = Starter(Position.DST, 6.0, points=10.0, share_left=0.75)

    assert projected_points([defence]) == pytest.approx(10.0 * 0.25 + 6.0 * 0.75)


def test_a_quarterback_and_his_own_receiver_on_one_side_widen_its_spread() -> None:
    quarterback = Starter(Position.QB, 20.0, club=KC, facing=LV)
    receiver = Starter(Position.WR, 15.0, club=KC, facing=LV)

    stacked = win_chance(
        [quarterback, receiver], [], side_points=35.0, opponent_points=0
    )

    one, other = typical_miss(Position.QB, 20.0), typical_miss(Position.WR, 15.0)
    assert stacked.spread == pytest.approx(
        math.sqrt(one**2 + other**2 + 2 * 0.38 * one * other)
    )


def test_a_receiver_against_his_own_quarterback_narrows_the_spread() -> None:
    quarterback = Starter(Position.QB, 20.0, club=KC, facing=LV)
    receiver = Starter(Position.WR, 15.0, club=KC, facing=LV)

    hedged = win_chance([quarterback], [receiver], side_points=20.0, opponent_points=15)

    one, other = typical_miss(Position.QB, 20.0), typical_miss(Position.WR, 15.0)
    assert hedged.spread == pytest.approx(
        math.sqrt(one**2 + other**2 - 2 * 0.38 * one * other)
    )


def test_a_quarterback_and_the_dst_facing_him_on_one_side_offset_each_other() -> None:
    quarterback = Starter(Position.QB, 20.0, club=KC, facing=LV)
    defence = Starter(Position.DST, 6.0, club=LV, facing=KC)
    elsewhere = Starter(Position.DST, 6.0, club=BUF, facing=None)

    facing = win_chance([quarterback, defence], [], side_points=26, opponent_points=0)
    apart = win_chance([quarterback, elsewhere], [], side_points=26, opponent_points=0)

    assert facing.spread < apart.spread
    assert apart.spread == pytest.approx(
        math.hypot(typical_miss(Position.QB, 20.0), typical_miss(Position.DST, 6.0))
    )


def test_players_in_different_games_are_independent() -> None:
    quarterback = Starter(Position.QB, 20.0, club=KC, facing=LV)
    receiver = Starter(Position.WR, 15.0, club=BUF, facing=None)

    chance = win_chance([quarterback, receiver], [], side_points=35, opponent_points=0)

    assert chance.spread == pytest.approx(
        math.hypot(typical_miss(Position.QB, 20.0), typical_miss(Position.WR, 15.0))
    )
