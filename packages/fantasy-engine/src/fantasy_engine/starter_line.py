"""Where starting quality begins at each position, week by week, and how far
each player's weeks sit from it.

A week's line at a position is the projection of the last player there who
starts when every team in the league fills its starting slots from the whole
pool by that week's projections. It is read from the league's size, its slots
and the week's projections, and never from any one team's roster.
"""

import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from .availability import BASIS_GAMES, GAMES_MISSED
from .position import Position

NEGLIGIBLE_WEEK_SHARE = 0.1
"""A week projected below this share of the player's median projected week is
one ESPN expects him to miss. ESPN usually withdraws such a week, but has left a
few with a token figure, 0.04 against 11 in the weeks either side. Across a
whole pool the next lowest week sat at 0.73 of its player's median."""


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
    fields it. Each player in projection order takes the open slot fewest
    candidates could fill, so a flex goes to whoever is left once the slots
    only one position can fill are taken.
    """
    pool = sorted(candidates, key=lambda candidate: -candidate.projection)
    open_seats = {slot: count * teams for slot, count in seats.items() if count > 0}
    eligible = Counter(slot for c in pool for slot in c.slots if slot in open_seats)
    lines: dict[Position, float] = {}
    for candidate in pool:
        if not open_seats:
            break
        fits = [slot for slot in candidate.slots if slot in open_seats]
        if not fits:
            continue
        slot = min(fits, key=lambda slot: (eligible[slot], slot))
        open_seats[slot] -= 1
        if not open_seats[slot]:
            del open_seats[slot]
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
    """The same, discounted by his position's measured rate of games missed."""


def season_value(
    position: Position,
    weeks: Sequence[ProjectedWeek],
    *,
    lines: Mapping[int, Mapping[Position, float]],
) -> SeasonValue:
    """What a player's projected weeks come to against the league's lines.

    `weeks` holds only weeks he has a game and a projection in. A week whose
    line is unknown counts towards his games and his average, but not towards
    any figure read against a line.
    """
    median = statistics.median(week.points for week in weeks) if weeks else 0.0
    played = [
        week
        for week in weeks
        if median <= 0 or week.points >= NEGLIGIBLE_WEEK_SHARE * median
    ]
    if not played:
        return SeasonValue(
            games=0,
            per_game=None,
            line_gap=None,
            points_above_line=None,
            expected_points_above_line=None,
        )
    margins = [
        week.points - line
        for week in played
        if (line := lines.get(week.scoring_period, {}).get(position)) is not None
    ]
    above = sum(max(0.0, margin) for margin in margins) if margins else None
    # The quarterback depth tier is a statement about role, which an in-season
    # projection may already carry, so only the position's rate applies.
    factor = 1 - GAMES_MISSED[position] / BASIS_GAMES
    return SeasonValue(
        games=len(played),
        per_game=statistics.fmean(week.points for week in played),
        line_gap=statistics.fmean(margins) if margins else None,
        points_above_line=above,
        expected_points_above_line=None if above is None else above * factor,
    )
