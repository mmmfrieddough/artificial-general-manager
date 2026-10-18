"""A backup estimate off by a constant reads exactly like one that is right:
the agent plans a starter's absence on the figure and nothing downstream can
tell."""

import pytest
from fantasy_engine import Position
from fantasy_engine.backup_estimate import already_promoted, promoted


def test_a_running_back_is_estimated_from_both_figures_with_its_range() -> None:
    estimate = promoted(Position.RB, starter=16.36, backup=6.81)

    expected = 5.31 + 0.293 * 16.36 + 0.482 * 6.81
    assert (estimate.estimate, estimate.low, estimate.high) == pytest.approx(
        (expected, expected - 3.1, expected + 2.5)
    )


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        (Position.WR, 2.59 + 0.203 * 15.0 + 0.650 * 8.0),
        (Position.TE, 2.65 + 0.189 * 15.0 + 0.613 * 8.0),
        (Position.QB, 10.48 + 0.227 * 15.0),
    ],
)
def test_each_position_has_its_own_formula(position: Position, expected: float) -> None:
    # A backup quarterback's figure counts for nothing.
    assert promoted(position, starter=15.0, backup=8.0).estimate == pytest.approx(
        expected
    )


def test_a_backup_already_promoted_keeps_his_figure_with_its_own_range() -> None:
    estimate = already_promoted(Position.RB, backup=12.74)

    assert (estimate.estimate, estimate.low, estimate.high) == pytest.approx(
        (12.74, 12.74 - 3.5, 12.74 + 2.9)
    )


def test_a_backup_already_promoted_moves_with_how_his_game_went() -> None:
    # Braelon Allen's week 4: every Jets running back opportunity against the
    # 62% his projection gave him, and 4.0 points under it.
    estimate = already_promoted(
        Position.RB, backup=12.74, share_gap=0.377, points_gap=-4.04
    )

    expected = 12.74 - 0.26 + 8.12 * 0.377 + 0.102 * -4.04
    assert (estimate.estimate, estimate.low, estimate.high) == pytest.approx(
        (expected, expected - 2.0, expected + 1.7)
    )


def test_a_quarterbacks_game_moves_nothing() -> None:
    estimate = already_promoted(Position.QB, backup=15.0, share_gap=0.2, points_gap=5.0)

    assert (estimate.estimate, estimate.low) == pytest.approx((15.0, 15.0 - 2.3))
