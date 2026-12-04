"""The chance one side of a fantasy matchup finishes ahead, from how far results
usually land from ESPN's projections.

The margin is treated as normal around the difference in the two sides'
projected points. Its spread adds up each starter's own spread over what is
left of his game, and the covariance between starters in the same NFL game.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from math import fsum
from statistics import NormalDist

from .position import Position
from .surprise import typical_miss

WIN_CHANCE_FORMULA_VERSION = "win-chance/1"


class Relation(Enum):
    TEAMMATES = "teammates"
    OPPONENTS = "opponents"


SAME_GAME_CORRELATION: Mapping[tuple[frozenset[Position], Relation], float] = {
    (frozenset({Position.QB, Position.DST}), Relation.OPPONENTS): -0.63,
    (frozenset({Position.K, Position.DST}), Relation.OPPONENTS): -0.39,
    (frozenset({Position.QB, Position.WR}), Relation.TEAMMATES): 0.38,
    (frozenset({Position.RB, Position.DST}), Relation.OPPONENTS): -0.30,
    (frozenset({Position.QB}), Relation.OPPONENTS): 0.28,
    (frozenset({Position.WR, Position.DST}), Relation.OPPONENTS): -0.27,
    (frozenset({Position.QB, Position.TE}), Relation.TEAMMATES): 0.27,
    (frozenset({Position.K, Position.DST}), Relation.TEAMMATES): 0.21,
}
"""Correlation between two players' misses in the same NFL game, by their
positions and whether they play for one club or face each other, fitted on
four seasons of misses each measured in the player's own spread. Only the
largest pairs are carried; the rest are near zero."""


@dataclass(frozen=True, slots=True)
class Starter:
    """One player in a starting seat, as his game stands."""

    position: Position
    projection: float
    """ESPN's pregame projection for the period."""

    points: float = 0.0
    """What he has scored so far in the period."""

    share_left: float = 1.0
    """How much of his game is still to be played: all of it before kickoff,
    none once it has ended, and none in a week his club does not play."""

    ruled_out: bool = False
    """He is barred from playing, ruled out during his game being the usual
    reason, so nothing more is expected of him."""

    club: int | None = None
    """The NFL club ESPN lists him under."""

    facing: int | None = None
    """The club his game this period is against, and nothing without one."""


@dataclass(frozen=True, slots=True)
class WeekGame:
    """The NFL game a player's club plays in the period, as far as it has gone."""

    club: int
    facing: int
    share_played: float | None
    """From 0 to 1, and nothing where how far it has gone could not be read."""


def starter_in_week(
    position: Position,
    *,
    projection: float | None,
    points: float | None,
    ruled_out: bool,
    game: WeekGame | None,
) -> Starter | None:
    """A player as his seat in a starting lineup counts, `game` being nothing
    where his club does not play in the period.

    Nothing where his projection or how far his game has gone cannot be read,
    since a spread missing one player understates the lineup's. A player
    barred from playing has nothing more expected of him, and one whose game
    is over has nothing left to project, so neither needs the projection ESPN
    may have withdrawn.
    """
    scored = points or 0.0
    if game is None:
        return Starter(position, 0.0, points=scored, share_left=0.0)
    if game.share_played is None:
        return None
    if projection is None and (ruled_out or game.share_played >= 1.0):
        projection = 0.0
    if projection is None:
        return None
    return Starter(
        position,
        projection,
        points=scored,
        share_left=1.0 - game.share_played,
        ruled_out=ruled_out,
        club=game.club,
        facing=game.facing,
    )


@dataclass(frozen=True, slots=True)
class WinChance:
    chance: float
    """That the first side finishes ahead, from 0 to 1."""

    margin: float
    """The first side's projected points less the second's."""

    spread: float
    """One standard deviation of the final margin around `margin`."""


def projected_points(starters: Iterable[Starter]) -> float:
    """A lineup's points so far plus what is projected for the rest of its
    games, the way ESPN projects a matchup side while it is played.

    A D/ST's points so far count only for the share of its game played, since
    its points-allowed score starts high and falls as the game goes on.
    """
    return fsum(
        (
            starter.points * (1.0 - starter.share_left)
            if starter.position is Position.DST
            else starter.points
        )
        + (0.0 if starter.ruled_out else starter.share_left * starter.projection)
        for starter in starters
    )


def _spread_left(starter: Starter) -> float:
    if starter.ruled_out or starter.share_left <= 0.0:
        return 0.0
    return typical_miss(starter.position, starter.projection) * math.sqrt(
        starter.share_left
    )


def _correlation(one: Starter, other: Starter) -> float:
    if one.club is None or other.club is None:
        return 0.0
    if one.club == other.club:
        relation = Relation.TEAMMATES
    elif one.facing == other.club:
        relation = Relation.OPPONENTS
    else:
        return 0.0
    key = (frozenset({one.position, other.position}), relation)
    return SAME_GAME_CORRELATION.get(key, 0.0)


def _spread(signed: Sequence[tuple[float, Starter]]) -> float:
    """The spread of a sum of starters' scores, each added or taken away by its
    sign, from their own spreads and the covariance of those in one NFL game."""
    spreads = [_spread_left(starter) for _, starter in signed]
    variance = fsum(spread * spread for spread in spreads)
    for i, (sign, one) in enumerate(signed):
        for j in range(i + 1, len(signed)):
            other_sign, other = signed[j]
            variance += (
                2.0
                * sign
                * other_sign
                * _correlation(one, other)
                * spreads[i]
                * spreads[j]
            )
    return math.sqrt(max(variance, 0.0))


def lineup_spread(starters: Iterable[Starter]) -> float:
    """One lineup's spread over what is left of its starters' games, which must
    all fall in one period: the same clubs in two weeks are two games."""
    return _spread([(1.0, starter) for starter in starters])


def win_chance(
    side: Sequence[Starter],
    opponent: Sequence[Starter],
    *,
    side_points: float,
    opponent_points: float,
) -> WinChance:
    """The chance `side` finishes ahead of `opponent`.

    `side_points` and `opponent_points` are what the margin is centred on:
    ESPN's own projection for each side where it publishes one, and
    `projected_points` over the lineup where it does not. The starters are
    what the spread is read from.
    """
    margin = side_points - opponent_points
    spread = _spread(
        [(1.0, starter) for starter in side] + [(-1.0, starter) for starter in opponent]
    )
    if spread == 0.0:
        chance = 1.0 if margin > 0.0 else 0.0
    else:
        chance = NormalDist().cdf(margin / spread)
    return WinChance(chance=chance, margin=margin, spread=spread)
