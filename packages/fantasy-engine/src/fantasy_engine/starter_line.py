"""Where starting quality begins at each position, week by week, and how far
each player's weeks sit from it.

A week's line at a position is the projection of the last player there who
starts when every team in the league fills its starting slots from the whole
pool by that week's projections.
"""

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from math import fsum

from .position import Position

NEGLIGIBLE_WEEK_SHARE = 0.1
"""A week projected below this share of the player's median projected week is
one ESPN expects him to miss: it usually withdraws such a week, but sometimes
leaves a token figure of a few hundredths instead."""


@dataclass(frozen=True, slots=True)
class LineCandidate:
    """One player as a week's line finds him."""

    position: Position
    slots: frozenset[int]
    """ESPN's slot ids for him, the bench and injured reserve among them."""

    projection: float


def starter_lines(
    candidates: Iterable[LineCandidate],
    *,
    seats: Mapping[int, int],
    teams: int,
) -> dict[Position, float]:
    """Each position's line for one week, and none for a position nobody
    there starts.

    `seats` is one lineup's starting slots by ESPN slot id, and every team
    fields it. Players are taken in projection order whenever the starters
    so far can be reseated to make room, which finds the highest-projected
    set of starters even where two flex slots each admit a position the other
    does not.
    """
    pool = sorted(candidates, key=lambda candidate: -candidate.projection)
    capacity = {slot: count * teams for slot, count in seats.items() if count > 0}
    holders: dict[int, list[int]] = {slot: [] for slot in capacity}

    def seat(index: int, tried: set[int]) -> bool:
        for slot in pool[index].slots & capacity.keys() - tried:
            tried.add(slot)
            held = holders[slot]
            if len(held) < capacity[slot]:
                held.append(index)
                return True
            for place, holder in enumerate(held):
                if seat(holder, tried):
                    held[place] = index
                    return True
        return False

    remaining = sum(capacity.values())
    lines: dict[Position, float] = {}
    for index, candidate in enumerate(pool):
        if not remaining:
            break
        if seat(index, set()):
            remaining -= 1
            lines[candidate.position] = candidate.projection
    return lines


@dataclass(frozen=True, slots=True)
class ProjectedWeek:
    scoring_period: int
    points: float


@dataclass(frozen=True, slots=True)
class SeasonValue:
    games: int
    """The weeks he is projected to play."""

    per_game: float | None
    line_gap: float | None
    """His average distance from his position's line over those weeks."""

    points_above_line: float | None
    """Each of those weeks' projection above its line, added up, a week below
    the line counting nothing."""

    expected_points_above_line: float | None
    """The same, each week counted for the chance he plays it."""


UNPROJECTED = SeasonValue(
    games=0,
    per_game=None,
    line_gap=None,
    points_above_line=None,
    expected_points_above_line=None,
)


def season_value(
    position: Position,
    weeks: Sequence[ProjectedWeek],
    *,
    lines: Mapping[int, Mapping[Position, float]],
    misses: Mapping[int, float],
    if_plays: Mapping[int, float] | None = None,
) -> SeasonValue:
    """What a player's projected weeks come to against the league's lines.

    `weeks` holds only weeks he has a game and a projection in. A week whose
    line is unknown counts towards his games and his average, but not towards
    any figure read against a line. `misses` is his chance of missing each week,
    none for a week left out, and `if_plays` what a hurt player scores in the
    weeks ESPN projects nothing for him, which only the expected points count.
    """
    median = statistics.median(week.points for week in weeks) if weeks else 0.0
    played = [
        week
        for week in weeks
        if median <= 0 or week.points >= NEGLIGIBLE_WEEK_SHARE * median
    ]
    returns = fsum(
        (1.0 - misses.get(week, 0.0)) * max(0.0, points - line)
        for week, points in (if_plays or {}).items()
        if (line := lines.get(week, {}).get(position)) is not None
    )
    if not played:
        return replace(UNPROJECTED, expected_points_above_line=returns or None)
    margins = {
        week.scoring_period: week.points - line
        for week in played
        if (line := lines.get(week.scoring_period, {}).get(position)) is not None
    }
    above = {week: max(0.0, margin) for week, margin in margins.items()}
    return SeasonValue(
        games=len(played),
        per_game=statistics.fmean(week.points for week in played),
        line_gap=statistics.fmean(margins.values()) if margins else None,
        points_above_line=sum(above.values()) if above else None,
        expected_points_above_line=sum(
            (1.0 - misses.get(week, 0.0)) * points for week, points in above.items()
        )
        + returns
        if above
        else None,
    )
