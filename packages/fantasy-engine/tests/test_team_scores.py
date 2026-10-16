"""The figures a fantasy team's weekly scores are summarized into."""

import pytest
from fantasy_engine import SCORE_FORMULA_VERSION, summarize_scores


def test_the_season_figures_cover_every_week_and_the_last_three_the_latest() -> None:
    summary = summarize_scores([100.0, 80.0, 130.0, 90.0, 140.0])

    assert summary is not None
    assert summary.sample == 5
    assert summary.mean == pytest.approx(108.0)
    assert summary.median == 100.0
    assert summary.last_three_sample == 3
    assert summary.last_three_mean == pytest.approx(120.0)
    assert summary.formula_version == SCORE_FORMULA_VERSION


def test_an_even_count_takes_the_median_between_the_middle_two() -> None:
    summary = summarize_scores([100.0, 80.0, 130.0, 90.0])

    assert summary is not None
    assert summary.median == pytest.approx(95.0)


def test_fewer_than_three_weeks_are_a_last_three_of_as_many_as_there_are() -> None:
    summary = summarize_scores([100.0, 81.0])

    assert summary is not None
    assert summary.last_three_sample == 2
    assert summary.last_three_mean == pytest.approx(90.5)


def test_no_finished_week_is_no_figure_rather_than_zero() -> None:
    assert summarize_scores([]) is None
