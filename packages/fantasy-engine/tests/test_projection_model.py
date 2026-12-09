"""ESPN's projection arithmetic inverted from lines it produced itself, and the
least squares the inversion stands on."""

import pytest
from fantasy_engine.projection_model import LeastSquares, invert, project_week
from projection_league import FIT_WEEKS, WEEKS, league, published


def test_inverted_inputs_rebuild_every_line_and_a_week_left_out_of_the_fit() -> None:
    season, inputs = league()
    state = published(season, inputs)
    inverted = invert(season, state, WEEKS, FIT_WEEKS)
    assert inverted is not None
    for week in WEEKS:
        rebuilt = project_week(season, inverted, week)
        lines = {pid: line for (pid, w), line in state.items() if w == week}
        assert rebuilt.keys() == lines.keys()
        for pid, (points, _, stats, _) in lines.items():
            assert rebuilt[pid][0] == pytest.approx(stats, rel=1e-9, abs=1e-12)
            assert rebuilt[pid][1] == pytest.approx(points, rel=1e-9, abs=1e-12)


def test_no_inputs_without_a_unit_clean_in_three_fit_weeks() -> None:
    season, inputs = league()
    assert invert(season, published(season, inputs), WEEKS[:2]) is None


def test_least_squares_take_the_minimum_norm_solution_of_a_dependent_system() -> None:
    # The first two columns are equal, so only their sum, 2, is determined.
    solver = LeastSquares([[1.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]])
    assert solver.rank == 2
    assert solver.solve([2.0, 3.0, 5.0]) == pytest.approx([1.0, 1.0, 3.0])
