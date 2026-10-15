"""A rule applied at the wrong position's rate, or to a stat it does not
score, still produces a plausible total."""

from fantasy_engine.scoring import ScoringRule, score

RECEPTIONS, YARDS, SACKS = 53, 42, 99
DEFENCE, RECEIVER = 16, 3


def test_each_stat_is_scored_by_its_rule_and_an_override_by_any_id_named() -> None:
    rules = {
        RECEPTIONS: ScoringRule(points=1.0),
        YARDS: ScoringRule(points=0.1),
        SACKS: ScoringRule(points=0.0, overrides={DEFENCE: 1.0}),
    }

    assert (
        score({RECEPTIONS: 6, YARDS: 80, 7: 3}, rules, position_ids=(RECEIVER,)) == 14.0
    )
    assert score({SACKS: 3}, rules, position_ids=(RECEIVER,)) == 0.0
    assert score({SACKS: 3}, rules, position_ids=(DEFENCE, 16)) == 3.0
