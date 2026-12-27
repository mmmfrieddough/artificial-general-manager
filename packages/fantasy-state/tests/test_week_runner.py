"""During games a new state arrives before the last one is finished. An answer
filed under the wrong state, or an old one shown as new, looks like any other."""

import socket
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from fantasy_engine import Season, season_odds
from fantasy_state import (
    MODEL_RUNS_PATH_VARIABLE,
    STATE_DIR_VARIABLE,
    runner,
    season_runner,
    season_stages,
    week_runner,
)
from fantasy_state.runner import open_work
from season_league import RUN_AT, reads
from standin_week import StandIn


@pytest.fixture(autouse=True)
def runs_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "runs.sqlite3"
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(path))
    return path


@pytest.fixture
def season() -> Season:
    return season_stages(reads()).season


def state(play: int) -> dict[str, Any]:
    return {"play": play, "teams": {"one": [60.0 + play, 40.0], "two": [70.0, 35.0]}}


def submit(
    kind: runner.Kind,
    play: int,
    *,
    at: int | None = None,
    runs: int = 1000,
    more: int = 0,
) -> None:
    week_runner.submit(
        kind,
        state(play),
        season=2026,
        league=2,
        period=16,
        state_at=RUN_AT + timedelta(seconds=play if at is None else at),
        runs=runs,
        refined=runs + more,
    )


def latest() -> week_runner.Week:
    found = week_runner.latest(2026, 2, 16)
    assert found is not None
    return found


def undisturbed(play: int, runs: int) -> object:
    return StandIn(most=runs).advance(
        state(play), seed=0, done=0, saved=None, runs=runs, deadline=float("inf")
    )[2]


def background(season: Season, runs: int = 2000) -> str:
    return season_runner.submit(
        season, season=2026, league=2, observed=RUN_AT, runs=runs
    )


def test_each_slice_goes_to_the_newest_state_and_the_last_answer_stays() -> None:
    kind = week_runner.week_kind(StandIn())
    submit(kind, 1)
    while runner.work([kind]):
        pass
    for play in range(2, 12):
        submit(kind, play)
        assert runner.work([kind])
        found = latest()
        assert found.state_at == RUN_AT + timedelta(seconds=play)
        assert found.runs == 250
        assert found.finished and found.finished.result == undisturbed(1, 1000)
        assert found.finished.state_at == RUN_AT + timedelta(seconds=1)
        with open_work(readonly=True) as db:
            assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] <= 3
    while runner.work([kind]):
        pass
    done = latest().finished
    assert done and done.result == undisturbed(11, 1000)
    assert (done.runs, done.model) == (1000, "stand-in")


def test_a_slice_that_only_draws_changes_no_answer() -> None:
    class Slow(StandIn):
        drew = False

        def advance(
            self, state: Mapping[str, Any], *, done: int, saved: Any, **given: Any
        ) -> tuple[int, Any, Any]:
            self.drew = not self.drew
            if self.drew:
                return done, None, None
            return super().advance(state, done=done, saved=saved, **given)

    kind = week_runner.week_kind(Slow())
    submit(kind, 1, runs=250, more=250)
    assert runner.work([kind])
    assert latest().finished is None
    assert runner.work([kind])
    first = latest().finished
    assert first and first.result == undisturbed(1, 250)
    assert runner.work([kind])
    assert latest().finished == first
    assert runner.work([kind])
    done = latest().finished
    assert done and (done.runs, done.result) == (500, undisturbed(1, 500))
    assert not runner.work([kind])


def test_a_state_arriving_mid_slice_leaves_the_slice_to_the_one_it_started_on() -> None:
    class Interrupted(StandIn):
        def advance(
            self, state: Mapping[str, Any], **given: Any
        ) -> tuple[int, Any, Any]:
            if state["play"] == 1:
                submit(kind, 2)
            return super().advance(state, **given)

    kind = week_runner.week_kind(Interrupted(most=1000))
    submit(kind, 1)
    assert runner.work([kind])
    found = latest()
    assert found.runs == 0
    assert found.finished and found.finished.result == undisturbed(1, 1000)
    assert runner.work([kind])
    done = latest().finished
    assert done and done.result == undisturbed(2, 1000)


def test_a_state_read_late_or_seen_again_never_moves_the_week_back() -> None:
    kind = week_runner.week_kind(StandIn(most=1000))
    submit(kind, 5)
    submit(kind, 4)
    assert latest().state_at == RUN_AT + timedelta(seconds=5)
    assert runner.work([kind])
    assert not runner.work([kind])
    submit(kind, 5, at=9)
    assert not runner.work([kind])
    done = latest().finished
    assert done and done.state_at == RUN_AT + timedelta(seconds=9)


def test_two_states_at_one_moment_leave_the_later_arrival() -> None:
    kind = week_runner.week_kind(StandIn())
    submit(kind, 1, at=5)
    assert runner.work([kind])
    submit(kind, 2, at=5)
    while runner.work([kind]):
        pass
    done = latest().finished
    assert done and done.result == undisturbed(2, 1000)
    with open_work(readonly=True) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1


def test_the_order_of_decisions_the_week_and_the_background(season: Season) -> None:
    kind = week_runner.week_kind(StandIn(most=1000))
    kinds = [season_runner.SEASON, kind]
    now = RUN_AT.now(RUN_AT.tzinfo)

    def ask(seed: int, due: timedelta | None, waiting: float | None = None) -> str:
        return season_runner.submit(
            season,
            season=2026,
            league=2,
            observed=RUN_AT,
            runs=10,
            seed=seed,
            needed=None if due is None else now + due,
            waiting=waiting,
        )

    jobs = {
        "background": background(season, 10),
        "tomorrow": ask(1, timedelta(days=1)),
        "long past": ask(4, timedelta(hours=-2)),
        "asked again": ask(5, timedelta(hours=-3)),
        "soon": ask(2, timedelta(minutes=10)),
        "waited on": ask(3, None, now.timestamp() + 60),
    }
    ask(5, timedelta(minutes=12))
    submit(kind, 1, more=1000)
    order = []
    while runner.work(kinds):
        finished = [
            name
            for name, job in jobs.items()
            if name not in order and season_runner.progress(job, 10).current.estimate
        ]
        order += finished or ["week"]
    assert order == [
        "soon",
        "asked again",
        "waited on",
        "week",
        "long past",
        "tomorrow",
        "background",
        # Only its first answer goes ahead of the rest.
        "week",
    ]


def test_season_work_is_untouched_by_the_week_and_by_a_restart(season: Season) -> None:
    job = background(season, 5000)
    for play in range(1, 6):
        # A new forecast has none of the draws the last process kept.
        kind = week_runner.week_kind(StandIn())
        submit(kind, play)
        assert runner.work([season_runner.SEASON, kind])
        assert season_runner.work()
    while runner.work([season_runner.SEASON, kind]):
        pass
    assert season_runner.progress(job, 5000).current.estimate == season_odds(
        season, runs=5000, seed=0
    )
    done = latest().finished
    assert done and done.result == undisturbed(5, 1000)


def test_a_waiting_caller_leaves_the_week_to_the_service() -> None:
    submit(week_runner.week_kind(StandIn()), 1)
    assert not season_runner.work()


def test_a_failure_keeps_the_last_answer_and_the_season_running(
    season: Season,
) -> None:
    class Broken(StandIn):
        def advance(
            self, state: Mapping[str, Any], **given: Any
        ) -> tuple[int, Any, Any]:
            if state["play"] == 2:
                raise KeyError("quarter")
            return super().advance(state, **given)

    kind = week_runner.week_kind(Broken(most=1000))
    submit(kind, 1)
    assert runner.work([kind])
    submit(kind, 2)
    job = background(season, 10)
    while runner.work([season_runner.SEASON, kind]):
        pass
    found = latest()
    assert found.failure == "KeyError: 'quarter'"
    assert found.finished and found.finished.result == undisturbed(1, 1000)
    assert season_runner.progress(job, 10).current.estimate
    submit(kind, 3)
    assert runner.work([kind])
    assert latest().failure is None


def test_jobs_saved_before_there_were_kinds_carry_on(
    season: Season, runs_path: Path
) -> None:
    job = background(season)
    assert season_runner.work()
    with open_work() as db:
        db.execute("ALTER TABLE jobs DROP COLUMN kind")
        db.execute("PRAGMA user_version = 1")
    assert background(season) == job
    while season_runner.work():
        pass
    assert season_runner.progress(job, 2000).current.estimate == season_odds(
        season, runs=2000, seed=0
    )


def test_week_wakes_reader_for_each_readable_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kind = week_runner.week_kind(StandIn(most=5))
    submit(kind, 1, runs=10, more=15)
    with (
        TemporaryDirectory(dir="/tmp") as directory,
        socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as reader,
    ):
        monkeypatch.setenv(STATE_DIR_VARIABLE, directory)
        reader.bind(str(runner.week_socket()))
        reader.setblocking(False)
        assert runner.work([kind])
        with pytest.raises(BlockingIOError):
            reader.recv(1)
        for runs in (10, 15, 20):
            assert runner.work([kind])
            assert reader.recv(1)
            first = latest().finished
            assert first and first.runs == runs
        reader.close()
        assert runner.work([kind])
        final = latest().finished
        assert final and final.runs == 25
