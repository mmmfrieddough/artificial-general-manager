"""How far a finished week's results landed from the projections in force for it.

A surprise is measured against how far ESPN usually misses for that position
and projection, so that a backup who was projected for nothing and scored
nothing does not read as a large departure, and a quarterback's ordinary week
does not crowd out every other position. That scaled figure only chooses and
orders the players; what is shown of each is the result, the projection, and
the difference between them.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .position import Position

MISS_VARIANCE: Mapping[Position, float] = {
    Position.QB: 3.37,
    Position.RB: 4.23,
    Position.WR: 4.73,
    Position.TE: 4.53,
    Position.K: 2.79,
    Position.DST: 6.81,
}
"""Variance of a player's weekly result per point of ESPN's weekly projection,
by position, fitted on five seasons under ESPN's standard PPR scoring. Other
common scoring rules move only the position they touch, and not far."""

SMALLEST_SCALED_PROJECTION = 5.0
"""Below this a result varies more per projected point than the constants
allow, so a smaller projection is scaled as though it were this one. It also
keeps a projection of zero from dividing by nothing."""

SURPRISES_PER_DIRECTION = 5


@dataclass(frozen=True, slots=True)
class PeriodResult:
    """One player's projection for a finished week and what he scored in it."""

    player_id: int
    position: Position
    projection: float
    actual: float

    @property
    def difference(self) -> float:
        return self.actual - self.projection


@dataclass(frozen=True, slots=True)
class Surprises:
    above: tuple[PeriodResult, ...]
    """Furthest above projection first."""

    below: tuple[PeriodResult, ...]
    """Furthest below projection first."""


def typical_miss(position: Position, projection: float) -> float:
    """One standard deviation of a result around this projection."""
    scaled = max(projection, SMALLEST_SCALED_PROJECTION)
    return math.sqrt(MISS_VARIANCE[position] * scaled)


def _scaled(result: PeriodResult) -> float:
    return result.difference / typical_miss(result.position, result.projection)


def largest_surprises(
    results: Sequence[PeriodResult], *, count: int = SURPRISES_PER_DIRECTION
) -> Surprises:
    """The furthest departures in each direction.

    A player who scored exactly his projection is in neither. Equal scaled
    departures go to the larger difference in points, then to the player id,
    so one week's results always choose the same players.
    """

    def furthest(result: PeriodResult) -> tuple[float, float, int]:
        return (-abs(_scaled(result)), -abs(result.difference), result.player_id)

    above = sorted((r for r in results if r.difference > 0), key=furthest)
    below = sorted((r for r in results if r.difference < 0), key=furthest)
    return Surprises(above=tuple(above[:count]), below=tuple(below[:count]))
