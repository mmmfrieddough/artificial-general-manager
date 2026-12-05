"""A record that keeps a change twice, or misses one, reads exactly like a right
one, and nothing would notice until the analysis ran on it."""

import sqlite3
from pathlib import Path

import pytest
from fantasy_state import (
    ProjectionChange,
    SqliteProjectionHistory,
    StatusChange,
    open_projection_history_store,
)
from fantasy_state.store import UnknownSchema

WEEK = {"season": 2026, "scoring_period": 4}
NONE = (1, None, None)


def rows(path: Path) -> list[tuple[float, int, float | None, str | None]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT seen_at, player_id, points, stats FROM projections ORDER BY rowid"
        ).fetchall()


def opened(path: Path) -> SqliteProjectionHistory:
    return open_projection_history_store(path)


def test_keeps_a_row_only_where_a_projection_changed(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    log = opened(path)
    assert log.record(**WEEK, lines={10: (1, 12.5, "a"), 11: NONE}, at=1.0) == 1
    assert log.record(**WEEK, lines={10: (1, 12.5, "a"), 11: NONE}, at=2.0) == 0
    assert log.record(**WEEK, lines={10: (2, 12.5, "a"), 11: NONE}, at=3.0) == 0
    assert (
        log.record(**WEEK, lines={10: (2, 12.5, "b"), 11: (1, 4.0, "c")}, at=4.0) == 2
    )
    assert log.record(**WEEK, lines={10: NONE, 11: (1, 4.0, "c")}, at=5.0) == 1
    log.close()

    assert rows(path) == [
        (1.0, 10, 12.5, "a"),
        (4.0, 10, 12.5, "b"),
        (4.0, 11, 4.0, "c"),
        (5.0, 10, None, None),
    ]


def test_a_restart_compares_against_what_was_kept(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    first = opened(path)
    first.record(**WEEK, lines={10: (1, 12.5, "a")}, at=1.0)
    first.record_ratings(**WEEK, ratings="r", at=1.0)
    first.close()

    second = opened(path)
    assert second.record(**WEEK, lines={10: (1, 12.5, "a")}, at=2.0) == 0
    week5 = {**WEEK, "scoring_period": 5}
    assert second.record(**week5, lines={10: (1, 12.5, "a")}, at=2.0) == 1
    assert not second.record_ratings(**WEEK, ratings="r", at=2.0)
    assert second.record_ratings(**week5, ratings="r", at=2.0)
    assert second.record_ratings(**WEEK, ratings="s", at=3.0)
    second.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM polls").fetchone() == (3,)
        assert connection.execute("SELECT COUNT(*) FROM ratings").fetchone() == (3,)
        # Every read, changed or not, so an unchanged rating is told apart
        # from one that was not read.
        reads = connection.execute("SELECT COUNT(*) FROM ratings_polls").fetchone()
        assert reads == (4,)
    reader = open_projection_history_store(path, readonly=True)
    assert reader.last_rated() == 3.0
    reader.close()


def test_keeps_a_status_row_only_where_one_changed(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    season = {"season": 2026}
    first = opened(path)
    assert (
        first.record_statuses(**season, statuses={10: "ACTIVE", 11: None}, at=1.0) == 1
    )
    assert (
        first.record_statuses(**season, statuses={10: "ACTIVE", 11: None}, at=2.0) == 0
    )
    first.close()

    second = opened(path)
    assert (
        second.record_statuses(
            **season, statuses={10: "QUESTIONABLE", 11: None}, at=3.0
        )
        == 1
    )
    assert second.record_statuses(**season, statuses={10: None, 11: None}, at=4.0) == 1
    second.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT seen_at, player_id, injury_status FROM statuses ORDER BY rowid"
        ).fetchall() == [
            (1.0, 10, "ACTIVE"),
            (3.0, 10, "QUESTIONABLE"),
            (4.0, 10, None),
        ]


STANDALONE_SCHEMA = """
CREATE TABLE polls (polled_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, players INTEGER NOT NULL);
CREATE TABLE projections (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, player_id INTEGER NOT NULL, points REAL,
    pro_team_id INTEGER, stats TEXT);
CREATE TABLE statuses (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    player_id INTEGER NOT NULL, injury_status TEXT);
CREATE TABLE ratings (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, ratings TEXT NOT NULL);
"""


def test_a_record_the_standalone_recorder_kept_carries_on_unbroken(
    tmp_path: Path,
) -> None:
    # The file it wrote has no schema version, and its last values are what
    # the first poll here compares against, so nothing it already holds is
    # kept a second time. Its first polls kept points without a stat line,
    # which a reader leaves out.
    path = tmp_path / "projections.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(STANDALONE_SCHEMA)
        connection.execute(
            "INSERT INTO projections VALUES (0.5, 2026, 4, 10, 12.0, 1, NULL)"
        )
        connection.execute(
            """INSERT INTO projections VALUES (1.0, 2026, 4, 10, 12.5, 1, '{"53":5}')"""
        )
        connection.execute("INSERT INTO polls VALUES (1.0, 2026, 4, 1)")
        connection.execute("INSERT INTO statuses VALUES (1.0, 2026, 10, 'ACTIVE')")
    connection.close()

    log = opened(path)
    assert log.record(**WEEK, lines={10: (1, 12.5, '{"53":5}')}, at=2.0) == 0
    assert log.record_statuses(season=2026, statuses={10: "ACTIVE"}, at=2.0) == 0
    assert log.last_rated() is None
    assert log.record_ratings(**WEEK, ratings="r", at=2.0)
    assert log.record(**WEEK, lines={10: (1, 13.0, '{"53":6}')}, at=3.0) == 1
    assert log.projection_changes(season=2026, player_ids=[10]) == (
        ProjectionChange(10, 4, 1.0, {53: 5}),
        ProjectionChange(10, 4, 3.0, {53: 6}),
    )
    log.close()

    assert rows(path) == [
        (0.5, 10, 12.0, None),
        (1.0, 10, 12.5, '{"53":5}'),
        (3.0, 10, 13.0, '{"53":6}'),
    ]


def test_reads_each_players_changes_in_the_order_they_came(tmp_path: Path) -> None:
    log = opened(tmp_path / "history.sqlite3")
    four = (1, 4.0, '{"53":4}')
    log.record(**WEEK, lines={10: (1, 12.5, '{"42":65,"53":6}'), 11: four}, at=1.0)
    log.record(
        season=2026, scoring_period=-1, lines={10: (1, 150.0, '{"53":75}')}, at=1.0
    )
    log.record(**WEEK, lines={10: NONE, 11: four}, at=2.0)
    log.record(season=2025, scoring_period=4, lines={10: (1, 9.0, '{"53":3}')}, at=0.5)
    log.record_statuses(season=2026, statuses={10: "OUT", 11: None}, at=2.0)

    assert log.projection_changes(season=2026, player_ids=[10]) == (
        ProjectionChange(10, 4, 1.0, {42: 65, 53: 6}),
        ProjectionChange(10, -1, 1.0, {53: 75}),
        ProjectionChange(10, 4, 2.0, None),
    )
    assert log.status_changes(season=2026, player_ids=[10, 11]) == (
        StatusChange(10, 2.0, "OUT"),
    )
    assert log.polled_between(season=2026) == (1.0, 2.0)
    assert log.polled_between(season=2024) is None
    assert log.last_polled() == 2.0
    log.record(**WEEK, lines={10: NONE}, at=900.0)
    assert log.gaps(season=2026, longer_than=600.0) == ((2.0, 900.0),)
    assert log.gaps(season=2026, longer_than=1000.0) == ()


def test_a_reader_opens_the_file_without_changing_it(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    opened(path).close()
    reader = open_projection_history_store(path, readonly=True)
    assert reader.last_polled() is None
    with pytest.raises(sqlite3.OperationalError):
        reader.record(**WEEK, lines={10: (1, 12.5, "a")}, at=1.0)
    reader.close()


def test_a_file_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(UnknownSchema):
        opened(path)
