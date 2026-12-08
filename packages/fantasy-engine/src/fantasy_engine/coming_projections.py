"""ESPN's coming projections: the lines it can be expected to publish once it
has run every update step the played week's games still owe them."""

from collections.abc import Callable, Iterable, Mapping, MutableMapping
from dataclasses import dataclass

from .projection_model import Inversion, K, Season, State, invert, project_week
from .projection_steps import Change, full_passes, steps
from .projection_update import Game, Passing, Pending, Played, Stats, predicted_inputs


@dataclass(frozen=True, slots=True)
class Coming:
    week: int
    """The played week, whose games ESPN is expected to take in."""

    lines: Mapping[tuple[int, int], tuple[Mapping[int, float], float]]
    """By player and week after the played one, the stat line ESPN can be
    expected to publish and its points under the PPR template. A kicker has
    none, since the model does not carry the update to his own figures."""

    pending: Mapping[int, Pending | None]
    """By club whose game in the played week is over, the steps still to come,
    and nothing where the history cannot tell."""


def coming_lines(
    season: Season,
    week: int,
    now: float,
    rewrites: Iterable[Change],
    state_at: Callable[[float], State | None],
    *,
    games: Mapping[int, Mapping[int, Game]],
    passing: Mapping[tuple[int, int], Passing],
    results: Mapping[tuple[int, int], tuple[int, Stats]],
    pregame: Mapping[int, tuple[int, Stats]],
    fumble_history: Mapping[int, tuple[float, float]],
    inversions: MutableMapping[tuple[int, float], Inversion | None],
) -> Coming | None:
    """The lines once ESPN has taken in `week`'s games, from its lines at `now`
    and the history before, or nothing where those lines do not read back
    into the model. `state_at` gives every weekly line live at a time, and
    `inversions` keeps the inputs read back at each moment of each played week
    between calls."""
    weeks = list(range(week + 1, season.last_week + 1))

    def inputs_at(at: float) -> Inversion | None:
        if (week, at) not in inversions:
            state = state_at(at)
            inversions[(week, at)] = (
                None if state is None or not weeks else invert(season, state, weeks)
            )
        return inversions[(week, at)]

    current = inputs_at(now)
    if current is None:
        return None
    found = steps(season, week, now, full_passes(rewrites, season), inputs_at)
    pending = {
        club: to_come for club, to_come in found.pending.items() if to_come is not None
    }
    played = Played(
        week=week,
        games=games,
        passing=passing,
        results=results,
        pregame=pregame,
        fumble_history=fumble_history,
        last_intake=now if found.last_intake is None else found.last_intake,
        last_rerating=now if found.last_rerating is None else found.last_rerating,
        now=now,
    )
    predicted = predicted_inputs(current, season, played, pending, found.held)
    lines: dict[tuple[int, int], tuple[Mapping[int, float], float]] = {}
    for later in weeks:
        for player, line in project_week(season, predicted, later).items():
            if season.pos(player) != K:
                lines[(player, later)] = line
    return Coming(week=week, lines=lines, pending=found.pending)
