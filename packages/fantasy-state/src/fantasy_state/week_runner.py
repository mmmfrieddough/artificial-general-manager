"""The league's current week as it stands during games, played out on the queue.

Only the newest state matters. A state replaced before it finished is dropped,
and the last finished answer stays until a newer one takes its place.
"""

import json
import logging
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from . import runner
from .runner import digest, open_work
from .season_model import SEASON_SEED

WEEK_RUNS = 4_000
"""How many runs make an answer."""

WEEK_REFINED_RUNS = 10_000
"""How many it is extended to while no newer state arrives."""

_logger = logging.getLogger(__name__)


class Forecast(Protocol):
    """Plays out what is left of the week. An answer depends on the state, the
    seed, and the run numbers alone. Draws a forecast keeps between slices save
    time, and it draws them again when they are gone."""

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
        """Continue from `done` runs toward `runs`, finishing at least one more
        and starting none after `deadline`, a reading of `time.monotonic()`.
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
        except Exception as error:
            # The next state is moments away, and season work has to go on.
            _logger.exception("week not forecast")
            raise ValueError(f"{type(error).__name__}: {error}") from error

    return runner.Kind("week", forecast.version, advance)


@dataclass(frozen=True)
class Answer:
    state_at: datetime
    computed: datetime
    runs: int
    model: str
    result: Any


@dataclass(frozen=True)
class Week:
    """The last finished answer, and how far the newest state has got."""

    finished: Answer | None
    state_at: datetime
    runs: int
    failure: str | None


def _question(season: int, league: int, period: int) -> str:
    return digest(["week", season, league, period])


def submit(
    kind: runner.Kind,
    state: Mapping[str, Any],
    *,
    season: int,
    league: int,
    period: int,
    state_at: datetime,
    runs: int = WEEK_RUNS,
    refined: int = WEEK_REFINED_RUNS,
) -> None:
    question = _question(season, league, period)
    with closing(open_work()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        runner.enqueue(
            db,
            kind,
            question=question,
            inputs=json.dumps(state, sort_keys=True),
            # The season's own seed, so a week and a season draw the same games.
            seed=SEASON_SEED,
            seen=state_at.timestamp(),
            targets=[(runs, None, None), (refined, None, None)],
        )
        # A slice still running commits to the state it started on.
        replaced = [
            (row["id"],)
            for row in db.execute(
                """
                SELECT id FROM jobs WHERE question=:question
                  AND id IS NOT (
                    SELECT id FROM jobs WHERE question=:question
                    ORDER BY seen DESC, rowid DESC LIMIT 1)
                  AND (claimed IS NULL OR claimed<:expired)
                  AND id IS NOT (
                    SELECT j.id FROM jobs j JOIN targets t ON t.job=j.id
                    WHERE j.question=:question AND t.answer IS NOT NULL
                    ORDER BY j.seen DESC, j.rowid DESC LIMIT 1)
            """,
                {"question": question, "expired": time.time() - runner.LEASE_SECONDS},
            )
        ]
        db.executemany("DELETE FROM targets WHERE job=?", replaced)
        db.executemany("DELETE FROM jobs WHERE id=?", replaced)


def latest(season: int, league: int, period: int) -> Week | None:
    """Read the week without starting or waiting for any work."""
    question = _question(season, league, period)
    with closing(open_work(readonly=True)) as db:
        db.execute("BEGIN")
        newest = db.execute(
            "SELECT * FROM jobs WHERE question=? ORDER BY seen DESC, rowid DESC LIMIT 1",
            (question,),
        ).fetchone()
        if newest is None:
            return None
        finished = db.execute(
            """
            SELECT * FROM jobs j WHERE question=?
              AND EXISTS(SELECT 1 FROM targets WHERE job=j.id AND answer IS NOT NULL)
            ORDER BY seen DESC, rowid DESC LIMIT 1
        """,
            (question,),
        ).fetchone()
    return Week(
        None
        if finished is None
        else Answer(
            datetime.fromtimestamp(finished["seen"], UTC),
            datetime.fromtimestamp(finished["computed"], UTC),
            finished["runs"],
            finished["model"],
            json.loads(finished["answer"]),
        ),
        datetime.fromtimestamp(newest["seen"], UTC),
        newest["runs"],
        newest["failure"],
    )
