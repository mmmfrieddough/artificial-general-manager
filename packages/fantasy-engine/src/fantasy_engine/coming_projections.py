"""ESPN's coming projections: the lines it can be expected to publish once it
has run every update step the played week's games still owe them."""

from collections.abc import Callable, Iterable, Mapping, MutableMapping
from dataclasses import dataclass

from .projection_chain import LATER_WEEKS, Chain, Linked
from .projection_model import Inversion, Season, State, invert, project_week
from .projection_steps import OVER, Change, Ratings, full_passes, steps
from .projection_update import Game, Passing, Pending, Played, Stats, predicted_inputs


def readable(season: Season, week: int) -> bool:
    """Whether enough weeks follow `week` to read ESPN's inputs from their
    lines."""
    return season.last_week - week >= LATER_WEEKS


@dataclass(frozen=True, slots=True)
class Coming:
    week: int
    """The played week, whose games ESPN is expected to take in."""

    lines: Mapping[tuple[int, int], Stats]
    """By player and week after the played one, the stat line ESPN can be
    expected to publish, and none where the inputs could not be read."""

    pending: Mapping[int, Pending | None]
    """By club whose game in the played week is over, the steps still to come,
    and nothing where the history cannot tell or a game of the club's is
    missing from `games`."""


def coming_lines(
    season: Season,
    week: int,
    now: float,
    rewrites: Iterable[Change],
    state_at: Callable[[float, range], State | None],
    *,
    games: Mapping[int, Mapping[int, Game]],
    passing: Mapping[tuple[int, int], Passing],
    results: Mapping[tuple[int, int], tuple[int, Stats]],
    pregame: Mapping[int, tuple[int, Stats]],
    fumble_history: Mapping[int, tuple[float, float]],
    kept: MutableMapping[tuple[int, float], Ratings | None],
    chain: Chain,
) -> Coming | None:
    """The lines once ESPN has taken in `week`'s games, from its lines at `now`,
    or before a pass not yet settled then, and the history before, or nothing
    where those lines do not read back into the model. Where fewer than
    `LATER_WEEKS` weeks follow the played one, each pass is read from the lines
    themselves, and the inputs are those `Linked` carries from the last read
    of that many weeks. `state_at` gives the lines of some weeks live at a
    time; `kept` holds what `steps` inverted at each earlier moment of each
    played week, and `chain` what the chain carried, between calls."""
    weeks = range(week + 1, season.last_week + 1)
    read = readable(season, week)
    passes = full_passes(rewrites, season)

    def inverted(at: float) -> Inversion | None:
        state = state_at(at, weeks)
        return None if state is None else invert(season, state, weeks)

    def ratings_at(at: float) -> Ratings | None:
        if not read:
            return None
        if (week, at) not in kept:
            found = inverted(at)
            kept[(week, at)] = (
                None
                if found is None
                else Ratings(
                    units=found["units"], defs=found["defs"], kickers=found["kickers"]
                )
            )
        return kept[(week, at)]

    linked = Linked(season, games, state_at, passes, chain)
    found = (
        steps(season, week, now, passes, ratings_at)
        if read
        else steps(
            season, week, now, passes, linked.ratings_at, lambda at: state_at(at, weeks)
        )
    )
    missing = {
        club
        for (club, w), (_, _, kickoff) in season.game.items()
        if w <= week and kickoff + OVER <= now and w not in games.get(club, {})
    }
    pending = {
        club: None if club in missing else to_come
        for club, to_come in found.pending.items()
    }
    current = inverted(found.at) if read else linked.inputs_at(found.at)
    if current is None:
        return None if read else Coming(week=week, lines={}, pending=pending)
    played = Played(
        week=week,
        games=games,
        passing=passing,
        results=results,
        pregame=pregame,
        fumble_history=fumble_history,
        last_intake=now if found.last_intake is None else found.last_intake,
        last_rerating=now if found.last_rerating is None else found.last_rerating,
        last_kicker_rerating=(
            now if found.last_kicker_rerating is None else found.last_kicker_rerating
        ),
        now=now,
    )
    predicted = predicted_inputs(
        current,
        season,
        played,
        {club: to_come for club, to_come in pending.items() if to_come is not None},
        found.held,
    )
    lines = {
        (player, later): stats
        for later in weeks
        for player, (stats, _) in project_week(season, predicted, later).items()
    }
    return Coming(week=week, lines=lines, pending=pending)
