"""Where ESPN's projection for the player it promotes can be expected to land
once it rules a starter out: the figure his line rebuilt on ESPN's arithmetic
scores, and the range ESPN's own figure fell in around it.

Until it rules on a starter who may sit, ESPN keeps his backup at a
backup-role figure, so none of its figures covers the week in which he sits.
These numbers estimate the figure ESPN gives the club-mate it promotes once it
does, never what that player will score.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from .position import Position

FIRST_WEEK: Mapping[Position, tuple[float, float]] = {
    Position.QB: (-2.04, 2.23),
    Position.RB: (-2.55, 1.79),
    Position.WR: (-1.50, 1.51),
    Position.TE: (-1.05, 1.20),
}
"""Where ESPN's figure landed around the estimate eight times in ten, as its
figure minus the estimate in PPR points, when it promoted a starter's
replacement for the first week of an absence, from 2018 to 2026's week 12,
each season estimated on stand-ins chosen and fitted on the others."""

LATER_WEEK: Mapping[Position, tuple[float, float]] = {
    Position.QB: (-1.87, 2.07),
    Position.RB: (-1.67, 1.52),
    Position.WR: (-1.34, 1.07),
    Position.TE: (-0.90, 1.10),
}
"""The same for a later week of the absence, carried on from ESPN's own
promotion for the club's last game."""

THIN_SHARE = 0.24
"""A running back number two's share of his club's backs' carries and targets
in its last game at or under which ESPN promoted someone else 40% to 50% of
the time."""


@dataclass(frozen=True, slots=True)
class BackupEstimate:
    estimate: float
    low: float
    high: float


def _around(
    position: Position, estimate: float, ranges: Mapping[Position, tuple[float, float]]
) -> BackupEstimate:
    low, high = ranges[position]
    return BackupEstimate(estimate=estimate, low=estimate + low, high=estimate + high)


def first_week(position: Position, estimate: float) -> BackupEstimate:
    return _around(position, estimate, FIRST_WEEK)


def later_week(position: Position, estimate: float) -> BackupEstimate:
    return _around(position, estimate, LATER_WEEK)
