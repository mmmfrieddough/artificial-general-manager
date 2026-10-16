"""Where a fantasy team's weekly scores sit across the season, and lately."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

SCORE_FORMULA_VERSION = "team-scores/1"

LAST_THREE = 3


@dataclass(frozen=True, slots=True)
class ScoreSummary:
    sample: int
    """The weeks the mean and the median are taken over."""

    mean: float
    median: float
    last_three_sample: int
    last_three_mean: float
    formula_version: str


def summarize_scores(scores: Sequence[float]) -> ScoreSummary | None:
    """The mean and median of every score, and the mean of the latest three,
    or nothing where there are no scores.

    `scores` run oldest first. Fewer than three make a latest three of all of
    them.
    """
    if not scores:
        return None
    last_three = scores[-LAST_THREE:]
    return ScoreSummary(
        sample=len(scores),
        mean=statistics.fmean(scores),
        median=statistics.median(scores),
        last_three_sample=len(last_three),
        last_three_mean=statistics.fmean(last_three),
        formula_version=SCORE_FORMULA_VERSION,
    )
