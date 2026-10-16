"""Expected points from a projection that allows nothing for injuries to come.

Before the season, ESPN's season projection is what a player scores appearing
in every game ESPN expects him to play, all seventeen for most players, which is
a different quantity from what the season is expected to return. The conversion
is a flat rate per position and tier, measured from how many games players
actually played.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

from .position import Position

# Derived by tools/nfl-availability; a re-derivation has to reach these too.
BASIS_GAMES = 17
"""The games the published projection assumes for a player expected to miss none."""

GAMES_MISSED: Mapping[Position, float] = {
    Position.QB: 2.51,
    Position.RB: 3.38,
    Position.WR: 2.56,
    Position.TE: 3.10,
    Position.K: 3.15,
    Position.DST: 0.0,  # A team defence does not miss games.
}

VACANT_SLOT_SHARE = (
    fmean(missed for missed in GAMES_MISSED.values() if missed) / BASIS_GAMES
)
"""How much of a season a starting slot spends empty, which is also what a
benched player is worth against a starter: they score only while the slot in
front of them is vacant. A team defence is out of the mean, its slot being the
one that never opens."""


def availability_rate(position: Position) -> float:
    """The share of his projected games a player at this position is expected
    to play, leaving out any role a quarterback's depth implies."""
    return 1 - GAMES_MISSED[position] / BASIS_GAMES


DEEP_QUARTERBACK_RANK = 17
"""The projection rank from which a quarterback is no longer a settled starter."""

DEEP_QUARTERBACK_GAMES_MISSED = 4.44


@dataclass(frozen=True, slots=True)
class SeasonProjection:
    """One player's season-long projection as ESPN publishes it preseason."""

    player_id: int
    position: Position
    raw_points: float


@dataclass(frozen=True, slots=True)
class ExpectedPoints:
    projection: SeasonProjection
    factor: float

    @property
    def expected_points(self) -> float:
        return self.projection.raw_points * self.factor


def convert_preseason_projections(
    projections: Sequence[SeasonProjection],
) -> tuple[ExpectedPoints, ...]:
    """Discount each projection by its position's measured availability rate.

    Quarterbacks this pool ranks at `DEEP_QUARTERBACK_RANK` or worse by
    projection carry the heavier deep rate, which is a statement about expected
    role. Preseason projections do not discount role themselves; a
    rest-of-season projection may already, so it is not converted here.
    """
    # The player id settles a tie in projected points, so a pool that arrives
    # in a different order lands the same quarterbacks either side of the tier.
    ranked = sorted(
        (p for p in projections if p.position is Position.QB),
        key=lambda p: (-p.raw_points, p.player_id),
    )
    deep = {p.player_id for p in ranked[DEEP_QUARTERBACK_RANK - 1 :]}

    def convert(projection: SeasonProjection) -> ExpectedPoints:
        deep_quarterback = (
            projection.position is Position.QB and projection.player_id in deep
        )
        games_missed = (
            DEEP_QUARTERBACK_GAMES_MISSED
            if deep_quarterback
            else GAMES_MISSED[projection.position]
        )
        return ExpectedPoints(
            projection=projection, factor=1 - games_missed / BASIS_GAMES
        )

    return tuple(convert(projection) for projection in projections)
