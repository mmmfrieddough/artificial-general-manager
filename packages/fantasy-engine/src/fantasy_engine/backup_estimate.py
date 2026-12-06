"""Where ESPN's projection for the player it promotes can be expected to land
once it rules a starter out.

Until it rules on a starter who may sit, ESPN keeps his backup at a
backup-role figure, so none of its figures covers the week in which he sits.
These numbers estimate the figure ESPN gives the club-mate it promotes once it
does, never what that player will score. A running back's, receiver's or tight
end's first week comes from his line rebuilt on ESPN's arithmetic. The
formulas here were fitted on ESPN's final pregame PPR projections for 2018 to
2025, from the starter's and backup's figures for their club's game before the
absence, so a league scored differently gets a rougher estimate from them.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from .position import Position


@dataclass(frozen=True, slots=True)
class Formula:
    """ESPN's figure for the promoted player: `intercept`, plus `starter` per
    point of the starter's figure for their club's last game, plus `backup` per
    point of the backup's figure for it."""

    intercept: float
    starter: float
    backup: float


FORMULAS: Mapping[Position, Formula] = {
    Position.QB: Formula(intercept=10.48, starter=0.227, backup=0.0),
    Position.RB: Formula(intercept=5.31, starter=0.293, backup=0.482),
    Position.WR: Formula(intercept=2.59, starter=0.203, backup=0.650),
    Position.TE: Formula(intercept=2.65, starter=0.189, backup=0.613),
}
"""A backup quarterback's figure adds nothing, since ESPN carries token or no
projections for one, and kickers and defences were not measured."""

RANGES: Mapping[Position, tuple[float, float]] = {
    Position.QB: (-2.4, 1.7),
    Position.RB: (-3.1, 2.5),
    Position.WR: (-2.2, 1.8),
    Position.TE: (-1.9, 1.6),
}
"""Where ESPN's figure landed around the estimate eight times in ten, as its
figure minus the estimate, when it promoted the club-mate the estimate was
made for."""

REPEAT_RANGES: Mapping[Position, tuple[float, float]] = {
    Position.QB: (-2.3, 2.1),
    Position.RB: (-3.5, 2.9),
    Position.WR: (-2.3, 1.6),
    Position.TE: (-1.9, 2.1),
}
"""The same around a backup's promoted figure from the week before, for the
next week of the absence."""


@dataclass(frozen=True, slots=True)
class Usage:
    """How far ESPN moves a promoted backup's figure for the next week of the
    absence: `intercept`, plus `share` per unit by which his share of his
    club's opportunities at the position in the promoted game beat the share
    his projection for it gave him, plus `points` per point he scored over that
    projection. Opportunities are carries and targets for a running back and
    targets for a receiver or tight end."""

    intercept: float
    share: float
    points: float


USAGE: Mapping[Position, Usage] = {
    Position.RB: Usage(intercept=-0.26, share=8.12, points=0.102),
    Position.WR: Usage(intercept=-0.50, share=3.36, points=0.095),
    Position.TE: Usage(intercept=0.07, share=0.97, points=0.120),
}
"""A quarterback's later week stays at his promoted figure."""

USAGE_RANGES: Mapping[Position, tuple[float, float]] = {
    Position.RB: (-2.0, 1.7),
    Position.WR: (-1.3, 1.5),
    Position.TE: (-1.8, 1.5),
}
"""The same as `REPEAT_RANGES`, around the figure `USAGE` has moved."""

MODEL_RANGES: Mapping[Position, tuple[float, float]] = {
    Position.RB: (-2.68, 1.98),
    Position.WR: (-1.52, 1.51),
    Position.TE: (-1.09, 1.18),
}
"""The same as `RANGES`, around the rebuilt line, from ESPN's 2018 to 2022
promotions with each season's estimates made on the other four's stand-ins."""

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


def promoted(position: Position, *, starter: float, backup: float) -> BackupEstimate:
    """The figure ESPN can be expected to give the backup once it rules the
    starter out, from both players' figures for their club's last game."""
    formula = FORMULAS[position]
    return _around(
        position,
        formula.intercept + formula.starter * starter + formula.backup * backup,
        RANGES,
    )


def modelled(position: Position, estimate: float) -> BackupEstimate:
    """The figure ESPN can be expected to give the backup, from his line
    rebuilt on its arithmetic and scored by the league's rules."""
    return _around(position, estimate, MODEL_RANGES)


def already_promoted(
    position: Position,
    *,
    backup: float,
    share_gap: float | None = None,
    points_gap: float | None = None,
) -> BackupEstimate:
    """The same where the starter missed their club's last game: ESPN promoted
    the backup then, and his figure for that game, moved by how the game went
    for him where `USAGE` covers the position and both gaps are known, is the
    estimate."""
    usage = USAGE.get(position)
    if usage is None or share_gap is None or points_gap is None:
        return _around(position, backup, REPEAT_RANGES)
    return _around(
        position,
        backup + usage.intercept + usage.share * share_gap + usage.points * points_gap,
        USAGE_RANGES,
    )
