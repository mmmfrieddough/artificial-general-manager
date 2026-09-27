"""The record keeping every change and nothing else, which nothing would notice
until the analysis ran on it."""

import sqlite3
from pathlib import Path

from projection_log import open_projection_log

WHERE = {"season": 2026, "league_id": 1, "scoring_period": 4}


def rows(path: Path) -> list[tuple[float, int, float | None]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT seen_at, player_id, points FROM projections ORDER BY rowid"
        ).fetchall()


def test_keeps_a_row_only_where_a_projection_changed(tmp_path: Path) -> None:
    path = tmp_path / "log.sqlite3"
    log = open_projection_log(path)
    assert log.record(**WHERE, points={10: 12.5, 11: None}, at=1.0) == 1
    assert log.record(**WHERE, points={10: 12.5, 11: None}, at=2.0) == 0
    assert log.record(**WHERE, points={10: 13.0, 11: 4.0}, at=3.0) == 2
    assert log.record(**WHERE, points={10: None, 11: 4.0}, at=4.0) == 1
    log.close()

    assert rows(path) == [
        (1.0, 10, 12.5),
        (3.0, 10, 13.0),
        (3.0, 11, 4.0),
        (4.0, 10, None),
    ]


def test_a_restart_compares_against_what_was_kept(tmp_path: Path) -> None:
    path = tmp_path / "log.sqlite3"
    first = open_projection_log(path)
    first.record(**WHERE, points={10: 12.5}, at=1.0)
    first.close()

    second = open_projection_log(path)
    assert second.record(**WHERE, points={10: 12.5}, at=2.0) == 0
    assert (
        second.record(**{**WHERE, "scoring_period": 5}, points={10: 12.5}, at=2.0) == 1
    )
    second.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM polls").fetchone() == (3,)
