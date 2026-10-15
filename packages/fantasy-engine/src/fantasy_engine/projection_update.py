"""How ESPN can be expected to move a player's projections for the weeks
after a game it has not yet taken in.

ESPN moves each projected stat by a share of how far the player's result beat
or missed his projection for it, the same share in every later week. It
chases role, carries and targets, and barely chases touchdowns. A kicker's or
a defence's projection moves too little with its own stats to estimate.
"""

from collections.abc import Mapping
from enum import Enum

from .position import Position


class Stat(Enum):
    PASS_ATTEMPTS = "pass attempts"
    COMPLETIONS = "completions"
    PASSING_YARDS = "passing yards"
    PASSING_TOUCHDOWNS = "passing touchdowns"
    INTERCEPTIONS = "interceptions"
    CARRIES = "carries"
    RUSHING_YARDS = "rushing yards"
    RUSHING_TOUCHDOWNS = "rushing touchdowns"
    TARGETS = "targets"
    RECEPTIONS = "receptions"
    RECEIVING_YARDS = "receiving yards"
    RECEIVING_TOUCHDOWNS = "receiving touchdowns"


RATES: Mapping[Position, Mapping[Stat, float]] = {
    Position.QB: {
        Stat.PASS_ATTEMPTS: 0.077,
        Stat.COMPLETIONS: 0.078,
        Stat.PASSING_YARDS: 0.054,
        Stat.PASSING_TOUCHDOWNS: 0.078,
        Stat.INTERCEPTIONS: 0.068,
        Stat.CARRIES: 0.103,
        Stat.RUSHING_YARDS: 0.083,
        Stat.RUSHING_TOUCHDOWNS: 0.065,
    },
    Position.RB: {
        Stat.CARRIES: 0.255,
        Stat.RUSHING_YARDS: 0.108,
        Stat.RUSHING_TOUCHDOWNS: 0.070,
        Stat.TARGETS: 0.193,
        Stat.RECEPTIONS: 0.165,
        Stat.RECEIVING_YARDS: 0.118,
        Stat.RECEIVING_TOUCHDOWNS: 0.020,
    },
    Position.WR: {
        Stat.CARRIES: 0.179,
        Stat.RUSHING_YARDS: 0.104,
        Stat.RUSHING_TOUCHDOWNS: 0.024,
        Stat.TARGETS: 0.164,
        Stat.RECEPTIONS: 0.137,
        Stat.RECEIVING_YARDS: 0.098,
        Stat.RECEIVING_TOUCHDOWNS: 0.040,
    },
    Position.TE: {
        Stat.CARRIES: 0.191,
        Stat.RUSHING_YARDS: 0.181,
        Stat.RUSHING_TOUCHDOWNS: 0.037,
        Stat.TARGETS: 0.177,
        Stat.RECEPTIONS: 0.155,
        Stat.RECEIVING_YARDS: 0.119,
        Stat.RECEIVING_TOUCHDOWNS: 0.054,
    },
}
"""The share of each stat's surprise ESPN moved a later week's projection by,
fitted over weeks 3 to 5 of 2026 by the projection recorder's fitting script.
Held out a week at a time, they cut the typical miss on next week's points
from 0.57 to 0.45."""


def expected_moves(
    position: Position,
    projected: Mapping[Stat, float],
    actual: Mapping[Stat, float],
) -> dict[Stat, float] | None:
    """How far each projected stat for any later week can be expected to move,
    from the played week's projection and result. Nothing for a position
    whose projection does not move with its own stats."""
    rates = RATES.get(position)
    if rates is None:
        return None
    return {
        stat: rate * (actual.get(stat, 0.0) - projected.get(stat, 0.0))
        for stat, rate in rates.items()
    }
