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


def rows(path: Path) -> list[tuple[float, int, float | None]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT seen_at, player_id, points FROM projections ORDER BY rowid"
        ).fetchall()


def test_keeps_a_row_only_where_a_projection_changed(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    log = recorder.Recorder(str(path))
    assert log.record(**WEEK, points={10: 12.5, 11: None}, at=1.0) == 1
    assert log.record(**WEEK, points={10: 12.5, 11: None}, at=2.0) == 0
    assert log.record(**WEEK, points={10: 13.0, 11: 4.0}, at=3.0) == 2
    assert log.record(**WEEK, points={10: None, 11: 4.0}, at=4.0) == 1
    log.close()

    assert rows(path) == [
        (1.0, 10, 12.5),
        (3.0, 10, 13.0),
        (3.0, 11, 4.0),
        (4.0, 10, None),
    ]


def test_a_restart_compares_against_what_was_kept(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    first = recorder.Recorder(str(path))
    first.record(**WEEK, points={10: 12.5}, at=1.0)
    first.close()

    second = recorder.Recorder(str(path))
    assert second.record(**WEEK, points={10: 12.5}, at=2.0) == 0
    assert (
        second.record(**{**WEEK, "scoring_period": 5}, points={10: 12.5}, at=2.0) == 1
    )
    second.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM polls").fetchone() == (3,)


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
    assert recorder.projections(payload, "1120264") == {1: 9.5, 2: None, 3: None}
