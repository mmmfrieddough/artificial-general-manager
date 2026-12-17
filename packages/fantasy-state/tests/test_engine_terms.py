"""An override reaching a player at another position inflates his points with
no sign that it did."""

from fantasy_engine.scoring import ScoringRule
from fantasy_state.engine_terms import league_points

RECEPTIONS, RECEIVER, TIGHT_END = 53, 3, 4


def test_an_override_scores_the_position_it_names_and_no_other() -> None:
    rules = {RECEPTIONS: ScoringRule(points=1.0, overrides={TIGHT_END: 1.5})}

    assert league_points({RECEPTIONS: 4}, rules, TIGHT_END) == 6.0
    assert league_points({RECEPTIONS: 4}, rules, RECEIVER) == 4.0


def test_yards_per_game_count_in_no_sum() -> None:
    passing_yards, per_game = 3, 22
    rules = {passing_yards: ScoringRule(0.04), per_game: ScoringRule(0.04)}

    assert league_points({passing_yards: 250.0, per_game: 500.0}, rules, 1) == 10.0
