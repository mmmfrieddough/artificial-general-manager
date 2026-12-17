"""The touchdown inputs carried from the last read of four later weeks: held
where typed, stepped by ESPN's rules where computed, and what a review types
afresh read from the lines."""

import pytest
from fantasy_engine.projection_chain import Chain, Linked
from fantasy_engine.projection_model import State
from fantasy_engine.projection_steps import BEFORE, OVER, Pass
from projection_league import by_the_rules, counted_games, league, published


@pytest.mark.parametrize("played", [3, 4, 5])
def test_typed_inputs_hold_computed_ones_follow_the_rules_and_a_review_is_read(
    played: int,
) -> None:
    season, inputs = league()
    reviewed = by_the_rules(inputs, played)
    retyped = next(unit for (club, _), unit in reviewed["units"].items() if club == 1)
    level = retyped["a"]
    assert level is not None
    retyped["a"] = level + 0.3
    reviewed["defs"][5]["D"] += 0.1
    over = {week: first + OVER for week, (first, _) in season.kickoffs.items()}
    # A pass after each week's games takes them in, and a review follows the
    # played week's.
    passes = [
        Pass(over[week] + 3600, over[week] + 3660) for week in range(2, played + 1)
    ]
    review = Pass(over[played] + 86400, over[played] + 86460)
    stages = [
        (p.start, published(season, by_the_rules(inputs, week)))
        for week, p in zip(range(2, played + 1), passes, strict=True)
    ] + [(review.start, published(season, reviewed))]
    asked: list[float] = []

    def state_at(at: float, weeks: range) -> State:
        asked.append(at)
        lines = next(lines for start, lines in reversed(stages) if start <= at)
        return {key: line for key, line in lines.items() if key[1] in weeks}

    chain = Chain()
    now = over[played] + 2 * 86400
    found = Linked(
        season, counted_games(season), state_at, [*passes, review], chain
    ).inputs_at(now)

    assert found is not None
    for key, unit in reviewed["units"].items():
        assert found["units"][key]["a"] == pytest.approx(unit["a"], abs=1e-9)
        assert found["units"][key]["m"] == pytest.approx(unit["m"], abs=1e-9)
    for club, defence in reviewed["defs"].items():
        assert found["defs"][club]["D"] == pytest.approx(defence["D"], abs=1e-9)
    # Anchored just before the first game of the fourth week from the end is
    # over, and carried on from the latest link by a later call.
    assert asked[0] == over[3] - BEFORE
    asked.clear()
    Linked(season, counted_games(season), state_at, [*passes, review], chain).inputs_at(
        now + 60.0
    )
    assert asked == [now + 60.0]
