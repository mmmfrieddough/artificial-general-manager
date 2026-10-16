"""Where a fantasy team's weekly scores sit across the season, and lately."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

SCORE_FORMULA_VERSION = "team-scores/1"

LAST_THREE = 3


@dataclass(frozen=True, slots=True)
class ScoreSummary:
    mean: float
    median: float
    last_three_weeks_mean: float | None
    """Nothing until three weeks have scores."""

    formula_version: str


def summarize_scores(scores: Sequence[float]) -> ScoreSummary | None:
    """The mean and median of every score, and the mean of the latest three,
    or nothing where there are no scores.

    `scores` run oldest first.
    """
    if not scores:
        return None
    return ScoreSummary(
        mean=statistics.fmean(scores),
        median=statistics.median(scores),
        last_three_weeks_mean=(
            statistics.fmean(scores[-LAST_THREE:])
            if len(scores) >= LAST_THREE
            else None
        ),
        formula_version=SCORE_FORMULA_VERSION,
    )
