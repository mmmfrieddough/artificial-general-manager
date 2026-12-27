"""A decision may arrive while the reference is running, or a new read may
arrive before either is finished. None may change which draws an answer used."""

import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from fantasy_engine import Season, TeamScore, compare_seasons, season_odds
from fantasy_engine.season_odds import SeasonTrials
from fantasy_engine.workers import pool
from fantasy_state import MODEL_RUNS_PATH_VARIABLE, runner, season_runner, season_stages
from fantasy_state.runner import open_work
from season_league import RUN_AT, reads


@pytest.fixture
def first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Season:
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(tmp_path / "runs.sqlite3"))
    return season_stages(reads()).season


def changed(first: Season) -> Season:
    return replace(first, scores={**first.scores, (5, 1): TeamScore(30.0, 7.0)})


def test_two_callers_join_and_extend_a_paired_run_across_restarts(
    first: Season,
) -> None:
    second = changed(first)

    def ask(count: int) -> str:
        return season_runner.submit(
            first,
            second,
            season=2026,
            league=2,
            observed=RUN_AT,
            runs=count,
            detail=True,
            seed=81,
        )

    with ThreadPoolExecutor(2) as pool:
        one, two = pool.map(ask, (73, 73))
    assert one == two
    assert season_runner.work(deadline=0)
    assert season_runner.wait(one, 73, 0).continuing
    complete = season_runner.wait(two, 73, time.monotonic() + 5)
    assert complete.current.estimate == compare_seasons(
        first, second, seed=81, detail=True, runs=73
    )
    assert ask(1151) == one
    before = season_runner.wait(one, 1151, 0)
    assert before.continuing and before.current == complete.current
    later = season_runner.wait(one, 1151, time.monotonic() + 5)
    assert later.current.estimate == compare_seasons(
        first, second, seed=81, detail=True, runs=1151
    )
    assert season_runner.progress(ask(73), 73).current == complete.current
    assert not season_runner.work()


def test_urgency_changes_the_order_without_changing_identity(first: Season) -> None:
    def submit(seed: int, urgent: bool = False) -> str:
        return season_runner.submit(
            first,
            season=2026,
            league=2,
            observed=RUN_AT + timedelta(seconds=seed),
            runs=18,
            seed=seed,
            needed=RUN_AT if urgent else None,
        )

    one = submit(1)
    two = submit(2)
    assert submit(1, True) == one
    assert season_runner.work()
    assert season_runner.progress(one, 18).current.estimate
    assert not season_runner.progress(two, 18).current.estimate


def test_a_new_read_mid_slice_preserves_both_prefixes_and_pinned_work(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    def submit(state: Season, attempt: int, runs: int = 2000) -> str:
        return season_runner.submit(
            state,
            season=2026,
            league=2,
            observed=RUN_AT + timedelta(seconds=attempt),
            runs=runs,
            attempt=attempt,
        )

    old = submit(first, 1)
    complete = season_runner.wait(old, 2000, time.monotonic() + 5).current
    assert submit(first, 2, 4000) == old
    pinned = season_runner.submit(
        first,
        season=2026,
        league=2,
        observed=RUN_AT,
        overrides=RUN_AT.isoformat(),
        runs=7,
    )
    started, finish = Event(), Event()
    advance = SeasonTrials.advance

    def pause(self: SeasonTrials, runs: int, *, deadline: float | None = None) -> None:
        started.set()
        assert finish.wait(5)
        advance(self, runs, deadline=0)

    with ThreadPoolExecutor(1) as pool, monkeypatch.context() as patch:
        patch.setattr(SeasonTrials, "advance", pause)
        running = pool.submit(season_runner.work)
        assert started.wait(5)
        try:
            new = submit(changed(first), 3)
            pending, current = season_runner.baseline(2026, 2, 3)
            assert current and pending and pending.previous == complete
            assert pending.current.estimate is None and pending.changed
            assert not season_runner.baseline(2026, 2, 4)[1]
            assert season_runner.progress(old, 4000).superseded
        finally:
            finish.set()
        assert running.result()
    assert season_runner.work(deadline=0)
    partial = season_runner.progress(new, 2000)
    assert partial.current.estimate == season_odds(changed(first), runs=1, seed=0)
    assert partial.previous == complete
    while season_runner.work():
        pass
    assert season_runner.progress(pinned, 7).current.estimate == season_odds(
        first, runs=7, seed=0
    )
    assert season_runner.progress(old, 4000).current.estimate == season_odds(
        first, runs=2001, seed=0
    )
    result = season_runner.progress(new, 2000)
    assert not result.continuing and result.previous is None
    assert result.current.estimate == season_odds(changed(first), runs=2000, seed=0)


def test_a_reclaimed_slice_can_commit_only_once(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = season_runner.submit(first, season=2026, league=2, observed=RUN_AT, runs=20)
    advance = SeasonTrials.advance

    def late(self: SeasonTrials, runs: int, *, deadline: float | None = None) -> None:
        monkeypatch.setattr(SeasonTrials, "advance", advance)
        with closing(open_work()) as db:
            db.execute("UPDATE jobs SET claimed=0")
        assert season_runner.work()
        advance(self, runs, deadline=0)

    monkeypatch.setattr(SeasonTrials, "advance", late)
    assert season_runner.work()
    assert season_runner.progress(job, 20).current.estimate == season_odds(
        first, runs=20, seed=0
    )
    assert not season_runner.work()


def test_a_manual_extension_before_first_render_preserves_the_baseline(
    first: Season,
) -> None:
    job = season_runner.submit(first, season=2026, league=2, observed=RUN_AT, runs=2100)
    extended = season_runner.wait(job, 2100, time.monotonic() + 5)
    assert extended.current.estimate == season_odds(first, runs=2100, seed=0)
    assert (
        season_runner.submit(first, season=2026, league=2, observed=RUN_AT, attempt=10)
        == job
    )
    found, current = season_runner.baseline(2026, 2, 10)
    assert current and found
    assert found.current.estimate == season_odds(first, runs=2000, seed=0)
    assert not season_runner.work()


def test_inputs_in_another_league_or_model_never_extend_a_run(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = season_runner.submit(
        first, season=2026, league=2, observed=RUN_AT, runs=10
    )
    assert season_runner.work()
    other = season_runner.submit(first, season=2026, league=3, observed=RUN_AT, runs=10)
    assert other != original
    monkeypatch.setattr(season_runner, "model_version", lambda: "updated")
    newer = season_runner.submit(
        first, season=2026, league=2, observed=RUN_AT + timedelta(seconds=1), runs=10
    )
    assert newer != original
    status = season_runner.progress(newer, 10)
    assert not status.current.estimate and status.previous
    assert status.changed == ("model version",)


def test_urgency_ends_at_the_count_the_decision_needed(first: Season) -> None:
    def ask(seed: int, count: int, due: int | None = None) -> str:
        return season_runner.submit(
            first,
            season=2026,
            league=2,
            observed=RUN_AT,
            runs=count,
            seed=seed,
            needed=None if due is None else RUN_AT + timedelta(seconds=due),
        )

    long = ask(1, 5000)
    next_decision = ask(2, 10, 5)
    assert ask(1, 10, 1) == long
    assert season_runner.work()
    assert season_runner.progress(long, 10).current.estimate
    assert ask(1, 10, 1) == long
    assert season_runner.work()
    assert season_runner.progress(next_decision, 10).current.estimate
    assert season_runner.progress(long, 5000).continuing


def test_a_short_manual_run_is_never_the_previous_reference(first: Season) -> None:
    one = season_runner.submit(first, season=2026, league=2, observed=RUN_AT, attempt=1)
    complete = season_runner.wait(one, 2000, time.monotonic() + 5)
    season_runner.submit(
        changed(first),
        season=2026,
        league=2,
        observed=RUN_AT + timedelta(seconds=1),
        runs=1,
    )
    assert season_runner.work()
    third = replace(first, chances={(3, 1): 0.1})
    season_runner.submit(
        third, season=2026, league=2, observed=RUN_AT + timedelta(seconds=2), attempt=3
    )
    pending, current = season_runner.baseline(2026, 2, 3)
    assert current and pending and pending.previous == complete.current


@pytest.mark.parametrize("gil", [True, False])
def test_a_detailed_pair_resumes_on_another_worker_count_without_roundoff(
    first: Season, monkeypatch: pytest.MonkeyPatch, gil: bool
) -> None:
    second = changed(first)
    job = season_runner.submit(
        first,
        second,
        season=2026,
        league=2,
        observed=RUN_AT,
        runs=2213,
        detail=True,
        seed=81,
    )
    assert season_runner.work(deadline=0)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 3)
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: gil)
    with pool() as workers:
        assert workers and workers.size == 3
        assert isinstance(
            workers.executor, ProcessPoolExecutor if gil else ThreadPoolExecutor
        )
        assert runner.work([season_runner.SEASON], workers, deadline=0)
        prefix = season_runner.progress(job, 2213).current.estimate
        assert prefix and prefix.runs == 1 + 3 * season_runner.BLOCK
        assert prefix == compare_seasons(
            first, second, runs=prefix.runs, seed=81, detail=True
        )
        while runner.work([season_runner.SEASON], workers):
            pass
    assert season_runner.progress(job, 2213).current.estimate == compare_seasons(
        first, second, seed=81, detail=True, runs=2213
    )


def test_one_decision_takes_the_pool_then_background_jobs_share_it(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    def ask(seed: int, runs: int, *, urgent: bool = False) -> str:
        return season_runner.submit(
            first,
            season=2026,
            league=2,
            observed=RUN_AT,
            seed=seed,
            runs=runs,
            waiting=time.time() + 60 if urgent else None,
        )

    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: False)
    one, two = ask(1, 3000), ask(2, 3000)
    urgent = ask(3, 2501, urgent=True)
    with pool() as workers:
        assert runner.work([season_runner.SEASON], workers, deadline=0)
        assert all(
            season_runner.progress(job, 3000).current.estimate is None
            for job in (one, two)
        )
        assert season_runner.progress(urgent, 2501).current.estimate == season_odds(
            first, runs=2 * season_runner.BLOCK, seed=3
        )
        while season_runner.progress(urgent, 2501).continuing:
            assert runner.work([season_runner.SEASON], workers)
        assert season_runner.progress(urgent, 2501).current.estimate == season_odds(
            first, runs=2501, seed=3
        )
        assert runner.work([season_runner.SEASON], workers, deadline=0)
        for seed, job in enumerate((one, two), 1):
            assert season_runner.progress(job, 3000).current.estimate == season_odds(
                first, runs=season_runner.BLOCK, seed=seed
            )


def test_small_targets_run_inline_and_one_core_needs_no_pool(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "process_cpu_count", lambda: 1)
    with pool() as workers:
        assert workers is None
    job = season_runner.submit(first, season=2026, league=2, observed=RUN_AT, runs=5000)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    with pool() as workers:
        assert runner.work([season_runner.SEASON], workers, deadline=0)
        assert season_runner.progress(job, 2000).current.estimate == season_odds(
            first, runs=1, seed=0
        )
        while runner.work([season_runner.SEASON], workers):
            pass
    assert season_runner.progress(job, 2000).current.estimate == season_odds(
        first, runs=2000, seed=0
    )
    assert season_runner.progress(job, 5000).current.estimate == season_odds(
        first, runs=5000, seed=0
    )


def test_a_new_target_inside_a_running_block_keeps_its_exact_prefix(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    def ask(runs: int) -> str:
        return season_runner.submit(
            first, season=2026, league=2, observed=RUN_AT, runs=runs, seed=7
        )

    job = ask(3000)
    started, finish = Event(), Event()
    block = season_runner._block

    def pause(item: runner.Job, numbers: range) -> SeasonTrials:
        started.set()
        assert finish.wait(5)
        return block(item, numbers)

    monkeypatch.setattr(season_runner, "_block", pause)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: False)
    with pool() as workers, ThreadPoolExecutor(1) as caller:
        running = caller.submit(
            runner.work, [season_runner.SEASON], workers, deadline=0
        )
        assert started.wait(5)
        try:
            assert ask(73) == job
        finally:
            finish.set()
        assert running.result()
        while runner.work([season_runner.SEASON], workers):
            pass
    for runs in (73, 3000):
        assert season_runner.progress(job, runs).current.estimate == season_odds(
            first, runs=runs, seed=7
        )


def test_waiting_caller_gives_a_late_service_the_next_slice(
    first: Season, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = season_runner.submit(
        first,
        season=2026,
        league=2,
        observed=RUN_AT,
        seed=8,
        runs=2200,
        waiting=time.time() + 10,
    )
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    monkeypatch.setattr(sys, "_is_gil_enabled", lambda: False)
    advanced = []
    with pool() as workers:
        # The service starts after the caller has taken its first slice.
        def check_queue(seconds: float) -> None:
            if season_runner.progress(job, 2200).current.estimate is None:
                time.sleep(seconds)
            else:
                while runner.work([season_runner.SEASON], workers):
                    advanced.append(job)

        monkeypatch.setattr(
            season_runner,
            "time",
            SimpleNamespace(monotonic=time.monotonic, sleep=check_queue),
        )
        result = season_runner.wait(job, 2200, time.monotonic() + 5)
        assert advanced
        assert result.current.estimate == season_odds(first, runs=2200, seed=8)
