"""Fantasy points from a stat line, under a league's own scoring rules."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ScoringRule:
    points: float
    """Per unit of the stat, wherever no override applies."""
    overrides: Mapping[int, float] = field(default_factory=dict)
    """Per unit, for the positions an override names."""


def score(
    stats: Mapping[int, float],
    rules: Mapping[int, ScoringRule],
    *,
    position_ids: Collection[int],
) -> float:
    """`stats` and `rules` share their stat keys. `position_ids` are every id
    an override may name the player's position by. A stat no rule scores is
    worth nothing, and since tiers and brackets are stats of their own, every
    rule is linear in its stat."""
    total = 0.0
    for stat, value in stats.items():
        rule = rules.get(stat)
        if rule is None:
            continue
        points = next(
            (rule.overrides[i] for i in position_ids if i in rule.overrides),
            rule.points,
        )
        total += value * points
    return total
