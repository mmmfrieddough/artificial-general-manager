"""Requests for the same season inputs share a stream of draws.
Each target preserves an answer as the stream advances past it."""

import json
import sqlite3
import time
from collections.abc import Sequence
from concurrent.futures import Future
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Any

from fantasy_engine import (
    Fixture,
    Result,
    Season,
    SeasonComparison,
    SeasonOdds,
    TeamOdds,
    TeamScore,
    Winner,
)
from fantasy_engine.season_odds import PlayoffOpponent, SeasonTrials
from fantasy_engine.workers import Workers

from . import runner
from .model_version import model_version
from .runner import digest, open_work
from .season_model import SEASON_RUNS, SEASON_SEED
from .store import UnknownSchema


def _encode(season: Season) -> dict[str, Any]:
    def results(rows: Sequence[Result]) -> list[dict[str, Any]]:
        return [dict(asdict(result), winner=result.winner.value) for result in rows]

    return {
        "divisions": sorted(season.divisions.items()),
        "played": results(season.played),
        "to_play": [asdict(game) for game in season.to_play],
        "playoff_periods": season.playoff_periods,
        "scores": [
            (key, asdict(score)) for key, score in sorted(season.scores.items())
        ],
        "playoff_teams": season.playoff_teams,
        "tiebreaker": season.tiebreaker,
        "reseed": season.reseed,
        "seeds": season.seeds,
        "playoff_results": results(season.playoff_results),
        "chances": sorted(season.chances.items()),
    }


def _decode(data: dict[str, Any]) -> Season:
    for key in ("played", "playoff_results"):
        data[key] = [
            Result(**row | {"winner": Winner(row["winner"])}) for row in data[key]
        ]
    data["divisions"] = dict(data["divisions"])
    data["to_play"] = [Fixture(**row) for row in data["to_play"]]
    data["scores"] = {tuple(key): TeamScore(**score) for key, score in data["scores"]}
    data["chances"] = {tuple(key): chance for key, chance in data["chances"]}
    return Season(**data)


type Estimate = SeasonOdds | SeasonComparison


def _estimate(answer: str) -> Estimate:
    data = json.loads(answer)

    def teams(key: str) -> tuple[TeamOdds, ...]:
        rows = []
        for row in data[key]:
            row["wins"] = tuple(tuple(pair) for pair in row["wins"])
            row["finish"] = tuple(row["finish"])
            row["advanced"] = tuple(row["advanced"])
            row["opponents"] = tuple(
                tuple(PlayoffOpponent(**one) for one in opponents)
                for opponents in row["opponents"]
            )
            rows.append(TeamOdds(**row))
        return tuple(rows)

    if "teams" in data:
        return SeasonOdds(data["runs"], data["seed"], teams("teams"))
    return SeasonComparison(
        data["runs"], data["seed"], teams("first"), teams("second"), teams("errors")
    )


@dataclass(frozen=True)
class Snapshot:
    identity: str
    model: str
    observed: datetime
    computed: datetime | None
    estimate: Estimate | None


@dataclass(frozen=True)
class Progress:
    current: Snapshot
    target: int
    continuing: bool
    superseded: bool
    previous: Snapshot | None
    changed: tuple[str, ...]


def _snapshot(row: sqlite3.Row) -> Snapshot:
    return Snapshot(
        row["id"],
        row["model"],
        datetime.fromtimestamp(row["observed"], UTC),
        datetime.fromtimestamp(row["computed"], UTC) if row["computed"] else None,
        _estimate(row["answer"]) if row["answer"] else None,
    )


def _changed(before: sqlite3.Row, after: sqlite3.Row) -> tuple[str, ...]:
    changes = []
    if before["model"] != after["model"]:
        changes.append("model version")
    for index, (old, new) in enumerate(
        zip(json.loads(before["inputs"]), json.loads(after["inputs"]), strict=True)
    ):
        for name in new:
            if new[name] != old.get(name):
                label = name.replace("_", " ")
                if name == "scores":
                    scores = {tuple(k): v for k, v in old[name]}
                    changed = [
                        f"team {team}, period {period}"
                        for (period, team), score in new[name]
                        if score != scores.get((period, team))
                    ]
                    if 0 < len(changed) <= 3:
                        label += " (" + ", ".join(changed) + ")"
                changes.append(("against " if index else "") + label)
    return tuple(changes)


def _trials(job: runner.Job) -> SeasonTrials:
    seasons = [_decode(item) for item in json.loads(job.inputs)]
    return SeasonTrials(*seasons, seed=job.seed, detail=job.detail, saved=job.saved)


def _answer(trials: SeasonTrials) -> runner.Slice:
    estimate = trials.odds() if trials.pair is None else trials.comparison()
    return runner.Slice(estimate.runs, trials.save(), json.dumps(asdict(estimate)))


def _advance(job: runner.Job, runs: int, deadline: float) -> runner.Slice:
    trials = _trials(job)
    trials.advance(min(runs, job.runs + 500), deadline=deadline)
    return _answer(trials)


def _block(job: runner.Job, numbers: range) -> SeasonTrials:
    trials = _trials(job)
    trials.play_block(numbers)
    return trials


BLOCK = 128
"""Runs a worker finishes before the service checks the clock. Even a paired
run with most of the season left should yield promptly to a new play."""


def _distribute(
    jobs: list[tuple[runner.Job, int]], deadline: float, workers: Workers
) -> list[runner.Slice | ValueError]:
    # Starting the pool can take longer than a short run.
    if len(jobs) == 1 and jobs[0][1] <= SEASON_RUNS:
        try:
            return [_advance(*jobs[0], deadline)]
        except ValueError as error:
            return [error]

    trials: list[SeasonTrials | ValueError] = []
    for job, _ in jobs:
        try:
            trials.append(_trials(job))
        except ValueError as error:
            trials.append(error)

    starts = [job.runs for job, _ in jobs]
    while True:
        pending: list[tuple[int, Future[SeasonTrials]]] = []
        for slot in range(workers.size):
            i = slot % len(jobs)
            job, stop = jobs[i]
            if starts[i] >= stop or isinstance(trials[i], ValueError):
                continue
            if slot >= len(jobs) and stop <= SEASON_RUNS:
                continue
            numbers = range(starts[i], min(starts[i] + BLOCK, stop))
            starts[i] = numbers.stop
            pending.append(
                (i, workers.executor.submit(_block, replace(job, saved=None), numbers))
            )
        for i, future in pending:
            current = trials[i]
            try:
                block = future.result()
                if isinstance(current, SeasonTrials):
                    current.include(block)
            except ValueError as error:
                trials[i] = error
        if (
            not pending
            or time.monotonic() >= deadline
            or any(start == stop for start, (_, stop) in zip(starts, jobs, strict=True))
        ):
            break
    return [one if isinstance(one, ValueError) else _answer(one) for one in trials]


SEASON = runner.Kind("season", lambda: model_version(), _advance, _distribute)


def submit(
    first: Season,
    second: Season | None = None,
    *,
    season: int,
    league: int,
    observed: datetime,
    overrides: str = "",
    runs: int = SEASON_RUNS,
    seed: int = SEASON_SEED,
    detail: bool = False,
    needed: datetime | None = None,
    waiting: float | None = None,
    attempt: int | None = None,
) -> str:
    """Include any historical date in overrides to keep that question separate
    from live updates. Supply an attempt to bind the reference to this job."""
    if runs < 1:
        raise ValueError("at least one run")
    question = digest([season, league, overrides, second is not None, seed, detail])
    inputs = json.dumps(
        [_encode(first)] + ([_encode(second)] if second else []), sort_keys=True
    )
    due = needed.timestamp() if needed else None
    targets = [(runs, due, waiting)]
    # The first call can be a large manual request. Preserve the exact
    # default prefix for the permanent series before crossing it.
    if (
        not overrides
        and second is None
        and seed == SEASON_SEED
        and not detail
        and runs > SEASON_RUNS
    ):
        targets.append((SEASON_RUNS, None, None))
    with closing(open_work()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        job = runner.enqueue(
            db,
            SEASON,
            question=question,
            inputs=inputs,
            seed=seed,
            seen=observed.timestamp(),
            targets=targets,
            detail=detail,
        )
        if attempt is not None:
            _bind(db, season, league, attempt, job, None)
    return job


def _bind(
    db: sqlite3.Connection,
    season: int,
    league: int,
    attempt: int,
    job: str | None,
    failure: str | None,
) -> None:
    db.execute(
        """
        INSERT INTO baseline VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(season,league) DO UPDATE SET attempt=excluded.attempt,
        job=excluded.job, failure=excluded.failure WHERE excluded.attempt>=attempt
    """,
        (season, league, attempt, job, failure),
    )


def unavailable(season: int, league: int, attempt: int, failure: str) -> None:
    with closing(open_work()) as db:
        _bind(db, season, league, attempt, None, failure)


def _read(
    db: sqlite3.Connection, job: str, runs: int, *, reference: bool = False
) -> Progress:
    # sqlite3.Row uses the first column with a given name. Put the requested
    # target before j.* so later draws cannot replace its saved estimate.
    row = db.execute(
        """
        SELECT coalesce(t.answer,j.answer) answer, coalesce(t.computed,j.computed) computed, j.*,
               (SELECT max(runs) FROM targets WHERE job=j.id) target,
               EXISTS(SELECT 1 FROM jobs newer WHERE newer.question=j.question AND newer.seen>j.seen) stale
        FROM jobs j LEFT JOIN targets t ON t.job=j.id AND t.runs=? WHERE j.id=?
    """,
        (runs, job),
    ).fetchone()
    if row["failure"]:
        raise ValueError(row["failure"])
    current = _snapshot(row)
    previous = None
    changed: tuple[str, ...] = ()
    if not current.estimate or current.estimate.runs < runs:
        old = db.execute(
            """
            SELECT t.answer, t.computed, j.* FROM jobs j JOIN targets t ON t.job=j.id
            WHERE j.question=? AND j.seen<? AND t.answer IS NOT NULL
              AND (?=0 OR t.runs=?)
            ORDER BY j.seen DESC, t.runs DESC LIMIT 1
        """,
            (row["question"], row["seen"], reference, SEASON_RUNS),
        ).fetchone()
        if old:
            previous = _snapshot(old)
            changed = _changed(old, row)
    return Progress(
        current,
        row["target"],
        row["runs"] < row["target"] and not row["stale"],
        bool(row["stale"]),
        previous,
        changed,
    )


def progress(job: str, runs: int) -> Progress:
    with closing(open_work(readonly=True)) as db:
        db.execute("BEGIN")
        return _read(db, job, runs)


def baseline(season: int, league: int, attempt: int) -> tuple[Progress | None, bool]:
    """The flag says whether the estimate applies to this recorder attempt."""
    with closing(open_work(readonly=True)) as db:
        db.execute("BEGIN")
        row = db.execute(
            "SELECT * FROM baseline WHERE season=? AND league=?", (season, league)
        ).fetchone()
        if not row:
            return None, False
        if not row["job"]:
            if row["attempt"] == attempt:
                raise ValueError(row["failure"])
            return None, False
        found = _read(db, row["job"], SEASON_RUNS, reference=True)
        return found, (
            row["attempt"] == attempt
            and found.current.model == model_version()
            and not found.superseded
        )


def revision() -> tuple[int, ...]:
    """Only the reference's work can prompt another render."""
    try:
        with closing(open_work(readonly=True)) as db:
            return tuple(
                hash(tuple(row))
                for row in db.execute(
                    """
                SELECT b.*, min(j.runs, ?), j.failure FROM baseline b LEFT JOIN jobs j ON j.id=b.job ORDER BY b.season, b.league
            """,
                    (SEASON_RUNS,),
                )
            )
    except (sqlite3.Error, UnknownSchema):
        return ()


def work(*, deadline: float | None = None) -> bool:
    return runner.work((SEASON,), deadline=deadline)


def wait(job: str, runs: int, deadline: float) -> Progress:
    """Work on the queue's seasons while waiting, even if the service is down.
    The deadline uses the monotonic clock. Other kinds are left to the service,
    which holds what their slices reuse."""
    # Give the service a chance to claim large jobs. A caller that keeps
    # renewing the lease would tie the whole job to one core.
    help_at = time.monotonic() + runner.SLICE_SECONDS
    while True:
        found = progress(job, runs)
        estimate = found.current.estimate
        if (
            not found.continuing
            or (estimate and estimate.runs >= runs)
            or time.monotonic() >= deadline
        ):
            return found
        now = time.monotonic()
        if runs > SEASON_RUNS and now < help_at < deadline:
            time.sleep(min(0.03, help_at - now))
        elif not work(deadline=deadline) or runs > SEASON_RUNS:
            time.sleep(0.03)
