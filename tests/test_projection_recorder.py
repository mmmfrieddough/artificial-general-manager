"""The recorder keeping every change and nothing else, which nothing would
notice until the analysis ran on it."""

import importlib.util
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest

RECORDER = (
    Path(__file__).parent.parent / "tools" / "projection-recorder" / "recorder.py"
)
WEEK = {"season": 2026, "scoring_period": 4}


@pytest.fixture(scope="module")
def recorder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("recorder", RECORDER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rows(path: Path) -> list[tuple[float, int, float | None, str | None]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT seen_at, player_id, points, stats FROM projections ORDER BY rowid"
        ).fetchall()


NONE = (1, None, None)


def test_keeps_a_row_only_where_a_projection_changed(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    log = recorder.Recorder(str(path))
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


def test_a_restart_compares_against_what_was_kept(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    first = recorder.Recorder(str(path))
    first.record(**WEEK, lines={10: (1, 12.5, "a")}, at=1.0)
    first.record_ratings(**WEEK, ratings="r", at=1.0)
    first.close()

    second = recorder.Recorder(str(path))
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


def test_an_empty_line_is_no_projection(recorder: ModuleType) -> None:
    payload = {
        "players": [
            {
                "player": {
                    "id": 1,
                    "stats": [
                        {"id": "1120264", "appliedTotal": 9.5, "stats": {"53": 4.0}}
                    ],
                }
            },
            {
                "player": {
                    "id": 2,
                    "stats": [{"id": "1120264", "appliedTotal": 0.0, "stats": {}}],
                }
            },
            {
                "player": {
                    "id": 3,
                    "stats": [
                        {"id": "1120265", "appliedTotal": 7.0, "stats": {"53": 3.0}}
                    ],
                }
            },
        ]
    }
    assert recorder.projections(payload, "1120264") == {
        1: (None, 9.5, '{"53":4.0}'),
        2: (None, None, None),
        3: (None, None, None),
    }


def test_keeps_a_status_row_only_where_one_changed(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    season = {"season": 2026}
    first = recorder.Recorder(str(path))
    assert (
        first.record_statuses(**season, statuses={10: "ACTIVE", 11: None}, at=1.0) == 1
    )
    assert (
        first.record_statuses(**season, statuses={10: "ACTIVE", 11: None}, at=2.0) == 0
    )
    first.close()

    second = recorder.Recorder(str(path))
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
