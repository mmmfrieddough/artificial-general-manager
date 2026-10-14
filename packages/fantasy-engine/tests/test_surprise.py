"""Which finished-week results count as the largest surprises in each direction."""

import pytest
from fantasy_engine import (
    PeriodResult,
    Position,
    largest_surprises,
    typical_miss,
)


def result(
    player_id: int, position: Position, projection: float, actual: float
) -> PeriodResult:
    return PeriodResult(
        player_id=player_id, position=position, projection=projection, actual=actual
    )


def ids(results: tuple[PeriodResult, ...]) -> list[int]:
    return [one.player_id for one in results]


def test_a_low_projection_moving_a_little_ranks_below_a_starter_moving_a_lot() -> None:
    # As a share of the projection the depth receiver's 1 to 4 is the larger
    # move, and it is the one a manager would not notice.
    chosen = largest_surprises(
        [
            result(1, Position.WR, 1.0, 4.0),
            result(2, Position.WR, 15.0, 40.0),
        ],
        count=1,
    )

    assert ids(chosen.above) == [2]


def test_a_backup_scoring_well_past_a_tiny_projection_is_a_surprise() -> None:
    chosen = largest_surprises(
        [
            result(1, Position.TE, 1.0, 9.0),
            result(2, Position.WR, 15.0, 22.0),
        ],
        count=1,
    )

    assert ids(chosen.above) == [1]


def test_the_same_miss_counts_for_more_where_the_position_varies_less() -> None:
    chosen = largest_surprises(
        [
            result(1, Position.K, 8.0, 18.0),
            result(2, Position.QB, 8.0, 18.0),
        ],
        count=1,
    )

    assert ids(chosen.above) == [1]


def test_both_directions_are_kept_and_ordered_furthest_first() -> None:
    chosen = largest_surprises(
        [
            result(1, Position.RB, 15.0, 30.0),
            result(2, Position.RB, 15.0, 20.0),
            result(3, Position.RB, 15.0, 2.0),
            result(4, Position.RB, 15.0, 10.0),
            result(5, Position.RB, 15.0, 15.0),
        ]
    )

    assert ids(chosen.above) == [1, 2]
    assert ids(chosen.below) == [3, 4]


def test_each_direction_is_bounded() -> None:
    chosen = largest_surprises(
        [result(n, Position.WR, 10.0, 10.0 + n) for n in range(1, 8)]
        + [result(-n, Position.WR, 10.0, 10.0 - n) for n in range(1, 8)],
        count=3,
    )

    assert ids(chosen.above) == [7, 6, 5]
    assert ids(chosen.below) == [-7, -6, -5]


def test_a_projection_of_zero_is_scaled_rather_than_divided_by() -> None:
    assert typical_miss(Position.WR, 0.0) == typical_miss(Position.WR, 5.0)
    assert typical_miss(Position.WR, 16.0) == pytest.approx(8.7, abs=0.05)


def test_equal_departures_choose_the_same_player_every_time() -> None:
    tied = [result(9, Position.WR, 2.0, 6.0), result(3, Position.WR, 1.0, 5.0)]

    first = largest_surprises(tied, count=1)

    assert first == largest_surprises(list(reversed(tied)), count=1)
    assert ids(first.above) == [3]
