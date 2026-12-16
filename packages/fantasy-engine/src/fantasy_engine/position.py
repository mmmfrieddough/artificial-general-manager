"""The positions a fantasy roster is built from, and the league's limits on them."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


class Position(Enum):
    QB = "QB"
    RB = "RB"
    WR = "WR"
    TE = "TE"
    K = "K"
    DST = "DST"


@dataclass(frozen=True, slots=True)
class PositionExcess:
    """A position a roster would hold more players of than its league allows."""

    position: Position
    held: int
    limit: int


def positions_over(
    held: Mapping[Position, int], limits: Mapping[Position, int]
) -> tuple[PositionExcess, ...]:
    """Each position a roster holding `held` carries more of than `limits`
    allows.

    ESPN counts a player at his primary position wherever he sits, and leaves
    one in an IR slot out. A position `limits` leaves out has no limit.
    """
    return tuple(
        PositionExcess(position=position, held=held.get(position, 0), limit=limit)
        for position, limit in limits.items()
        if held.get(position, 0) > limit
    )
