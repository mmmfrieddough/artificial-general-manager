"""SQLite locks the whole queue while its last connection closes, which takes as
long as the disk does. A reader that gives up loses an answer that is there."""

import sqlite3
import time
from datetime import timedelta
from pathlib import Path
from threading import Timer
from types import SimpleNamespace

import pytest
from fantasy_state import (
    MODEL_RUNS_PATH_VARIABLE,
    lineup_runner,
    season_runner,
    store,
    week_runner,
)
from fantasy_state.lineup_runner import Answer, Question, Side
from season_league import RUN_AT
from standin_week import StandIn

HELD_SECONDS = 0.5


@pytest.fixture(autouse=True)
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(tmp_path / "runs.sqlite3"))
    week_runner.submit(
        week_runner.week_kind(StandIn()),
        {},
        season=2026,
        league=2,
        period=16,
        state_at=RUN_AT + timedelta(seconds=1),
        runs=1000,
        refined=1000,
    )
    return tmp_path / "runs.work.sqlite3"


def lock(path: Path, change: str) -> None:
    """Keep every other connection out for a while, then commit `change`."""
    db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    db.execute("PRAGMA locking_mode=EXCLUSIVE")
    db.execute("BEGIN IMMEDIATE")
    db.execute(change)

    def release() -> None:
        db.execute("COMMIT")
        db.close()

    Timer(HELD_SECONDS, release).start()


def test_readers_wait_for_a_locked_queue(queue: Path) -> None:
    lock(queue, "UPDATE jobs SET runs=250")
    week = week_runner.latest(2026, 2, 16)
    assert week and week.runs == 250

    lock(queue, "INSERT INTO baseline VALUES (2026, 2, 1, NULL, 'no schedule')")
    with pytest.raises(ValueError, match="no schedule"):
        season_runner.baseline(2026, 2, 1)


def test_a_lineup_question_outwaits_a_lock_longer_than_one_read_does(
    queue: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store, "_BUSY_TIMEOUT_MS", 50)
    looks: list[float] = []

    def sleep(seconds: float) -> None:
        # The question is on the queue once its asker has looked and found nothing.
        if not looks:
            lock(
                queue,
                "UPDATE jobs SET runs=1024, computed=1, answer='0.5' WHERE kind='lineup'",
            )
        looks.append(seconds)
        time.sleep(seconds)

    monkeypatch.setattr(
        lineup_runner,
        "time",
        SimpleNamespace(time=time.time, monotonic=time.monotonic, sleep=sleep),
    )
    side = Side(1, (), None)
    question = Question(2026, 2, 16, {0: 1}, side, side, search=False)
    assert lineup_runner.ask(question, seconds=10) == Answer(1024, 0.5)
