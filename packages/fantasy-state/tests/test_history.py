"""A history that keeps a change twice, misses one, or loses an attempt reads
exactly like a right one, and nothing would notice until it was queried."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fantasy_state import (
    RATINGS,
    REST_OF_SEASON,
    SEASON,
    TEMPLATE,
    WEEK,
    Fact,
    PlayerChange,
    ProjectionChange,
    SourceState,
    SqliteHistory,
    open_history_store,
)
from fantasy_state.store import UnknownSchema


def week(player: int, n: int, stats: str | None) -> Fact:
    return Fact("projections", (2026, player, WEEK, n), (stats,))


def details(player: int, status: str | None, team: int = 3, season: int = 2026) -> Fact:
    return Fact("players", (season, player), ("Name", team, 2, "[2,23]", status, None))


def read(log: SqliteHistory, at: float, *facts: Fact, source: str = TEMPLATE) -> int:
    return log.record_attempt(
        source=source,
        started_at=at - 0.5,
        finished_at=at,
        outcome="read",
        season=2026,
        scope={"first_week": 4},
        entries=len(facts),
        facts=facts,
    )


def rows(path: Path, sql: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(sql).fetchall()


def test_keeps_a_row_only_where_a_value_changed(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    log = open_history_store(path)
    assert read(log, 1.0, week(10, 4, '{"53":5}'), week(11, 4, None)) == 1
    assert read(log, 2.0, week(10, 4, '{"53":5}'), week(11, 4, None)) == 0
    assert read(log, 3.0, week(10, 4, '{"53":6}'), week(11, 4, '{"53":1}')) == 2
    assert read(log, 4.0, week(10, 4, None), week(11, 4, '{"53":1}')) == 1
    assert read(log, 4.0, details(10, "ACTIVE"), details(11, None)) == 2
    assert read(log, 5.0, details(10, "ACTIVE", team=4), details(11, None)) == 1
    # A season's first read keeps everything afresh, so what stands at its
    # start is in that season's own rows.
    assert read(log, 6.0, details(10, "ACTIVE", team=4, season=2027)) == 1
    log.close()

    assert rows(path, "SELECT attempt_id, player_id, stats FROM projections") == [
        (1, 10, '{"53":5}'),
        (3, 10, '{"53":6}'),
        (3, 11, '{"53":1}'),
        (4, 10, None),
    ]
    assert rows(
        path, "SELECT attempt_id, season, player_id, pro_team_id FROM players"
    ) == [
        (5, 2026, 10, 3),
        (5, 2026, 11, 3),
        (6, 2026, 10, 4),
        (7, 2027, 10, 4),
    ]


def test_every_attempt_is_kept_whatever_came_of_it(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    log = open_history_store(path)
    read(log, 1.0, week(10, 4, '{"53":5}'))
    log.record_attempt(
        source=RATINGS, started_at=1.0, finished_at=1.2, outcome="not_due"
    )
    log.record_attempt(
        source=TEMPLATE,
        started_at=2.0,
        finished_at=2.1,
        outcome="failed",
        failure="transport",
    )
    log.close()

    assert rows(
        path,
        "SELECT id, source, outcome, failure, season, scope, entries, changed"
        " FROM attempts",
    ) == [
        (1, TEMPLATE, "read", None, 2026, '{"first_week": 4}', 1, 1),
        (2, RATINGS, "not_due", None, None, None, None, 0),
        (3, TEMPLATE, "failed", "transport", None, None, None, 0),
    ]


def test_a_restart_compares_against_what_was_kept(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    first = open_history_store(path)
    read(first, 1.0, week(10, 4, '{"53":5}'), details(10, "OUT"))
    read(first, 1.0, Fact("ratings", (77, 2026), ("r",)), source=RATINGS)
    first.close()

    second = open_history_store(path)
    assert read(second, 2.0, week(10, 4, '{"53":5}'), details(10, "OUT")) == 0
    assert read(second, 2.0, Fact("ratings", (77, 2026), ("r",)), source=RATINGS) == 0
    # Another league's ratings are a key of their own.
    assert read(second, 3.0, Fact("ratings", (78, 2026), ("r",)), source=RATINGS) == 1
    second.close()


def test_reads_each_players_changes_in_the_order_they_came(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(
        log,
        1.0,
        week(10, 4, '{"42":65,"53":6}'),
        Fact("projections", (2026, 10, SEASON, None), ('{"53":75}',)),
        week(11, 4, '{"53":4}'),
        details(10, None),
    )
    read(log, 2.0, week(10, 4, None), details(10, "OUT"))
    log.record_attempt(
        source=TEMPLATE,
        started_at=0.4,
        finished_at=0.5,
        outcome="read",
        season=2025,
        facts=[
            Fact("projections", (2025, 10, REST_OF_SEASON, None), ('{"53":3}',)),
            details(10, "OUT", season=2025),
        ],
    )

    assert log.projection_changes(season=2026, player_ids=[10]) == (
        ProjectionChange(10, WEEK, 4, 1, 1.0, {42: 65, 53: 6}),
        ProjectionChange(10, SEASON, None, 1, 1.0, {53: 75}),
        ProjectionChange(10, WEEK, 4, 2, 2.0, None),
    )
    assert log.player_changes(season=2026, player_ids=[10]) == (
        PlayerChange(10, 1, 1.0, 2, None),
        PlayerChange(10, 2, 2.0, 2, "OUT"),
    )
    assert log.read_between(source=TEMPLATE, season=2026) == (1.0, 2.0)
    assert log.read_between(source=TEMPLATE, season=2024) is None
    assert log.read_between(source=RATINGS, season=2026) is None
    log.record_attempt(
        source=TEMPLATE, started_at=500, finished_at=500, outcome="failed"
    )
    read(log, 900.0, week(10, 4, None))
    assert log.gaps(source=TEMPLATE, season=2026, longer_than=600.0) == ((2.0, 900.0),)
    assert log.gaps(source=TEMPLATE, season=2026, longer_than=1000.0) == ()


def test_each_source_says_when_it_was_last_read_and_since_when_it_was_due(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    assert log.sources() == ()
    for at in (1.0, 2.0):
        log.record_attempt(
            source=RATINGS, started_at=at, finished_at=at, outcome="not_due"
        )
    read(log, 3.0)
    assert log.sources() == (
        SourceState(RATINGS, 2.0, None, None, None),
        SourceState(TEMPLATE, 3.0, 3.0, 3.0, None),
    )

    # Bound from here: the ratings are due from their first attempt since.
    for at in (4.0, 5.0):
        log.record_attempt(
            source=RATINGS,
            started_at=at,
            finished_at=at,
            outcome="failed",
            failure="refused",
        )
    read(log, 6.0, source=RATINGS)
    log.record_attempt(
        source=RATINGS, started_at=7.0, finished_at=7.0, outcome="failed"
    )
    assert log.sources()[0] == SourceState(RATINGS, 7.0, 6.0, 4.0, None)


def test_a_reader_opens_the_file_without_changing_it(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    open_history_store(path).close()
    reader = open_history_store(path, readonly=True)
    assert reader.sources() == ()
    with pytest.raises(sqlite3.OperationalError):
        read(reader, 1.0, week(10, 4, '{"53":5}'))
    reader.close()


def test_a_file_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(UnknownSchema):
        open_history_store(path)
