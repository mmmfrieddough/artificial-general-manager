"""An estimate that chased a result as far as the result went would read a
three-touchdown day as a new star."""

import pytest
from fantasy_engine import Position
from fantasy_engine.projection_update import RATES, Stat, expected_moves


def test_each_stat_moves_by_its_share_of_the_surprise() -> None:
    moves = expected_moves(
        Position.WR,
        {Stat.TARGETS: 6.0, Stat.RECEIVING_TOUCHDOWNS: 0.4},
        {Stat.TARGETS: 12.0, Stat.RECEIVING_TOUCHDOWNS: 3.0},
    )

    assert moves is not None
    assert moves[Stat.TARGETS] == pytest.approx(6.0 * RATES[Position.WR][Stat.TARGETS])
    # A touchdown surprise moves the projection far less than a role one.
    assert moves[Stat.RECEIVING_TOUCHDOWNS] < 0.15
    assert moves[Stat.RUSHING_YARDS] == 0.0


def test_kickers_and_defences_get_no_estimate() -> None:
    assert expected_moves(Position.K, {}, {}) is None
    assert expected_moves(Position.DST, {}, {}) is None
