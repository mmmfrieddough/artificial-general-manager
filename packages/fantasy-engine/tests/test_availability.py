"""A discount applied at the wrong rate reads exactly like one applied at the
right rate: every player still has a number, and the board still looks ordered.
"""

from fantasy_engine import (
    Position,
    SeasonProjection,
    convert_preseason_projections,
)
from fantasy_engine.availability import DEEP_QUARTERBACK_RANK

ONE_OF_EACH = tuple(
    SeasonProjection(player_id=player_id, position=position, raw_points=200.0)
    for player_id, position in enumerate(Position, start=1)
)

TIED_TOP_QB, TIED_DEEP_QB = 901, 902


def quarterbacks(count: int) -> tuple[SeasonProjection, ...]:
    """Ranked by projection, so the last of them sits `count` deep."""
    return tuple(
        SeasonProjection(
            player_id=300 + rank, position=Position.QB, raw_points=400.0 - rank
        )
        for rank in range(1, count + 1)
    )


def test_each_position_is_discounted_at_its_own_measured_rate() -> None:
    converted = convert_preseason_projections(ONE_OF_EACH)

    assert {c.projection.position: round(c.factor, 4) for c in converted} == {
        Position.QB: 0.8524,
        Position.RB: 0.8012,
        Position.WR: 0.8494,
        Position.TE: 0.8176,
        Position.K: 0.8147,
        Position.DST: 1.0,
    }


def test_a_quarterback_the_pool_ranks_deep_carries_the_heavier_rate() -> None:
    pool = quarterbacks(DEEP_QUARTERBACK_RANK)

    converted = convert_preseason_projections(pool)

    starters = converted[: DEEP_QUARTERBACK_RANK - 1]
    assert len({line.factor for line in starters}) == 1
    assert round(converted[-1].factor, 4) == 0.7388


def test_the_tier_falls_the_same_way_however_the_pool_arrives() -> None:
    # Tied on projection either side of the boundary, which is where an
    # order-dependent ranking hands the two of them each other's factor.
    tied = 1.0
    pool = (
        *quarterbacks(DEEP_QUARTERBACK_RANK - 2),
        SeasonProjection(player_id=TIED_DEEP_QB, position=Position.QB, raw_points=tied),
        SeasonProjection(player_id=TIED_TOP_QB, position=Position.QB, raw_points=tied),
    )

    forward = convert_preseason_projections(pool)
    backward = convert_preseason_projections(pool[::-1])

    factors = {line.projection.player_id: line.factor for line in forward}
    assert factors == {line.projection.player_id: line.factor for line in backward}
    assert factors[TIED_TOP_QB] > factors[TIED_DEEP_QB]


def test_only_quarterbacks_are_ranked_into_the_deep_tier() -> None:
    # Projected below every quarterback in a pool deep enough for the tier to
    # fire, which is where a ranking that ignored position would catch him.
    back = SeasonProjection(player_id=950, position=Position.RB, raw_points=1.0)

    among_deep_quarterbacks = convert_preseason_projections(
        (*quarterbacks(DEEP_QUARTERBACK_RANK), back)
    )

    assert among_deep_quarterbacks[-1].factor == (
        convert_preseason_projections((back,))[0].factor
    )
