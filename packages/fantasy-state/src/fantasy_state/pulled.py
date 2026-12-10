"""Weeks ESPN pulled from a player, withdrawing its projection or cutting it to
a token, and what it projected before."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from fantasy_engine.scoring import ScoringRule as Rule

from .engine_terms import league_points
from .history import SqliteHistory

PULLED = 0.1
"""A figure under this share of the one before it is ESPN pulling the week, as
it does with a token figure, rather than moving it."""


def pulled(figure: float | None, before: float) -> bool:
    """Whether ESPN's figure for a week, nothing where it withdrew it, pulls the
    week rather than moving it from `before`."""
    return figure is None or figure < PULLED * before


@dataclass(frozen=True, slots=True)
class PulledWeek:
    points: float
    """What ESPN projected before it pulled the week, in the league's rules."""

    pulled_at: float
    """The read that first saw it pulled."""


def pulled_weeks(
    history: SqliteHistory,
    *,
    season: int,
    positions: Mapping[int, int],
    weeks: Iterable[int],
    rules: Mapping[int, Rule],
) -> dict[tuple[int, int], PulledWeek]:
    """The weeks ESPN has pulled from these players, by player and week, given
    each player's position. A week pulled before the history began has no
    figure from before and is left out."""
    real: dict[tuple[int, int], float] = {}
    pulled_at: dict[tuple[int, int], float] = {}
    for change in history.weekly_changes(
        season=season, player_ids=positions, weeks=weeks
    ):
        key = (change.player_id, change.week)
        figure = (
            None
            if change.stats is None
            else league_points(change.stats, rules, positions[change.player_id])
        )
        if figure is not None and (key not in real or not pulled(figure, real[key])):
            real[key] = figure
            pulled_at.pop(key, None)
        elif key in real:
            pulled_at.setdefault(key, change.seen_at)
    return {
        key: PulledWeek(real[key], at) for key, at in pulled_at.items() if real[key] > 0
    }
