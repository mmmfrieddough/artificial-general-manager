"""Dating a projection to the wrong moment, which nothing downstream can catch.

The reference states the first-seen time as a fact the model reasons from, and
a wrong one reads exactly like a right one.
"""

from collections.abc import Iterator
from pathlib import Path

from fantasy_state import SqliteProjectionObservations, open_projection_observations

SEASON = 2026
LEAGUE = 99
WEEK = 3
STARTER = 11


def _open(path: Path, *times: float) -> SqliteProjectionObservations:
    clock: Iterator[float] = iter(times)
    return open_projection_observations(path, now=lambda: next(clock))


def _observe(
    observations: SqliteProjectionObservations, points: float, week: int = WEEK
) -> None:
    observations.observe(
        season=SEASON, league_id=LEAGUE, scoring_period=week, points={STARTER: points}
    )


def _changed(
    observations: SqliteProjectionObservations,
    points: float,
    week: int = WEEK,
) -> dict[int, float]:
    return observations.changed(
        season=SEASON,
        league_id=LEAGUE,
        scoring_period=week,
        points={STARTER: points},
    )


def test_a_figure_that_has_only_ever_held_one_value_has_no_moment(
    tmp_path: Path,
) -> None:
    observations = _open(tmp_path / "observations.sqlite3", 100.0, 200.0)

    for _ in range(2):
        _observe(observations, 18.75)

    assert _changed(observations, 18.75) == {}


def test_a_replaced_figure_is_dated_to_the_read_that_replaced_it(
    tmp_path: Path,
) -> None:
    observations = _open(tmp_path / "observations.sqlite3", 100.0, 200.0, 300.0)

    _observe(observations, 18.75)
    _observe(observations, 14.5)
    _observe(observations, 14.5)

    assert _changed(observations, 14.5) == {STARTER: 200.0}


def test_a_move_too_small_to_render_is_still_a_move(tmp_path: Path) -> None:
    # Both render as "proj 18.8", so a record keeping what the reference shows
    # would report a figure that had moved as one that never did.
    observations = _open(tmp_path / "observations.sqlite3", 100.0, 200.0)

    _observe(observations, 18.75)
    _observe(observations, 18.79)

    assert _changed(observations, 18.79) == {STARTER: 200.0}


def test_next_week_replaces_last_week_rather_than_revising_it(tmp_path: Path) -> None:
    # A different week's figure answers a different question, so arriving is
    # not the same as replacing and neither week reports a change.
    observations = _open(tmp_path / "observations.sqlite3", 100.0, 200.0)

    _observe(observations, 18.75)
    _observe(observations, 9.25, week=WEEK + 1)

    assert _changed(observations, 9.25, week=WEEK + 1) == {}
    assert _changed(observations, 18.75) == {}


def test_what_was_seen_outlives_the_process_that_saw_it(tmp_path: Path) -> None:
    path = tmp_path / "observations.sqlite3"
    first = _open(path, 100.0)
    _observe(first, 18.75)
    first.close()

    second = _open(path, 200.0)
    _observe(second, 14.5)

    assert _changed(second, 14.5) == {STARTER: 200.0}


def test_a_moment_belongs_to_the_value_it_was_recorded_against(
    tmp_path: Path,
) -> None:
    # A turn ESPN refused can be served a document older than the one the
    # newer figure came from, and lending that figure's moment to this one
    # would tell the model a value had just moved to what it always was.
    observations = _open(tmp_path / "observations.sqlite3", 100.0, 200.0)

    _observe(observations, 18.75)
    _observe(observations, 14.5)

    assert _changed(observations, 18.75) == {}
    assert _changed(observations, 14.5) == {STARTER: 200.0}
