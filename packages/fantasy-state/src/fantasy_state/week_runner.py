"""The league's current week as it stands during games, played out on the queue.

Only the newest state matters. A state replaced before it finished is dropped,
and the last finished answer stays until a newer one takes its place.
"""

import json
import logging
import sqlite3
import time
from collections.abc import Mapping
from concurrent.futures import BrokenExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from . import runner
from .runner import digest, open_work
from .season_model import SEASON_SEED

WEEK_RUNS = 4_000
"""How many runs make a first answer where most games have to be drawn."""

WEEK_CHANGED_RUNS = 1_000
"""How many make one where at least half the games keep the draws they had. Few
enough to be done before the next play."""

WEEK_REFINED_RUNS = 10_000
"""How many every game is brought to before any is given more."""

WEEK_MOST_RUNS = 100_000
"""How many each game is given in the end, while nothing else is waiting."""

_logger = logging.getLogger(__name__)


class Forecast(Protocol):
    """Plays out what is left of the week. A fully refined answer depends on the
    state and the seed alone, and one on the way there also on what the forecast had
    drawn before. What it says of the last plays depends on the answers shown before
    it. Draws it keeps between slices save time, and it draws them again when they
    are gone."""

    def version(self) -> str: ...

    def advance(
        self,
        state: Mapping[str, Any],
        *,
        seed: int,
        done: int,
        saved: Any,
        runs: int,
        deadline: float,
    ) -> tuple[int, Any, Any]:
        """Continue from `done` runs until at least `runs`, stopping soon after
        `deadline`, a reading of `time.monotonic()`. A slice may finish no run if
        the forecast itself keeps what it drew, since `saved` is then dropped.
        Returns the runs finished in all, what the next slice needs as `saved`,
        and the answer so far, the last two as JSON values."""


def week_kind(forecast: Forecast) -> runner.Kind:
    def advance(job: runner.Job, runs: int, deadline: float) -> runner.Slice:
        try:
            done, saved, answer = forecast.advance(
                json.loads(job.inputs),
                seed=job.seed,
                done=job.runs,
                saved=None if job.saved is None else json.loads(job.saved),
                runs=runs,
                deadline=deadline,
            )
            return runner.Slice(done, json.dumps(saved), json.dumps(answer))
        except (ValueError, BrokenExecutor):
            raise
        except Exception as error:
            # Anything else would leave the job to be tried again.
            # A newer state replaces it soon, and other jobs share the queue.
            _logger.exception("week not forecast")
            raise ValueError(f"{type(error).__name__}: {error}") from error

    return runner.Kind("week", forecast.version, advance)


@dataclass(frozen=True)
class Answer:
    job: str
    """Tells apart two states of the same moment."""

    state_at: datetime
    computed: datetime
    runs: int
    """How many each game has, or on average once all have `WEEK_REFINED_RUNS`."""

    model: str
    result: Any


@dataclass(frozen=True)
class Week:
    """The last finished answer, and how far the newest state has got."""

    finished: Answer | None
    state_at: datetime
    runs: int
    failure: str | None
    model: str
    """The version that plays the newest state."""


def _question(season: int, league: int, period: int) -> str:
    return digest(["week", season, league, period])


def _current(db: sqlite3.Connection, question: str) -> tuple[Any, Any]:
    """The newest state's job, and the newest one to have reached a target."""
    newest = db.execute(
        "SELECT * FROM jobs WHERE question=? ORDER BY seen DESC, rowid DESC LIMIT 1",
        (question,),
    ).fetchone()
    finished = db.execute(
        """
        SELECT * FROM jobs j WHERE question=?
          AND EXISTS(SELECT 1 FROM targets WHERE job=j.id AND answer IS NOT NULL)
        ORDER BY seen DESC, rowid DESC LIMIT 1
    """,
        (question,),
    ).fetchone()
    return newest, finished


def submit(
    kind: runner.Kind,
    state: Mapping[str, Any],
    *,
    season: int,
    league: int,
    period: int,
    state_at: datetime,
    runs: int,
    refined: int,
    failure: str | None = None,
) -> None:
    """Queue the week as it stands, or with `failure`, record why it cannot be
    played from there."""
    question = _question(season, league, period)
    with closing(open_work()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        job = runner.enqueue(
            db,
            kind,
            question=question,
            inputs=json.dumps(state, sort_keys=True),
            # The season's own seed, so a week and a season draw the same games.
            seed=SEASON_SEED,
            seen=state_at.timestamp(),
            targets=[] if failure else [(runs, None, None), (refined, None, None)],
        )
        if failure:
            db.execute("UPDATE jobs SET failure=? WHERE id=?", (failure, job))
        newest, finished = _current(db, question)
        # A slice still running has yet to commit to the job it claimed.
        replaced = db.execute(
            """
            DELETE FROM jobs WHERE question=? AND id IS NOT ? AND id IS NOT ?
              AND (claimed IS NULL OR claimed<?) RETURNING id
        """,
            (
                question,
                newest["id"],
                finished and finished["id"],
                time.time() - runner.LEASE_SECONDS,
            ),
        ).fetchall()
        db.executemany("DELETE FROM targets WHERE job=?", replaced)


def latest(season: int, league: int, period: int) -> Week | None:
    """Read the week without starting or waiting for any work."""
    question = _question(season, league, period)
    with closing(open_work(readonly=True)) as db:
        db.execute("BEGIN")
        newest, finished = _current(db, question)
    if newest is None:
        return None
    return Week(
        None
        if finished is None
        else Answer(
            finished["id"],
            datetime.fromtimestamp(finished["seen"], UTC),
            datetime.fromtimestamp(finished["computed"], UTC),
            finished["runs"],
            finished["model"],
            json.loads(finished["answer"]),
        ),
        datetime.fromtimestamp(newest["seen"], UTC),
        newest["runs"],
        newest["failure"],
        newest["model"],
    )
