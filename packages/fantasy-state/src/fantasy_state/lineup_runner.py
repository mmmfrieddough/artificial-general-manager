"""Ask the service that holds this week's simulated NFL games what a fantasy
lineup makes of them.

The games are in that service's memory alone, so a question goes over the shared
queue, ahead of its other work, and the caller waits.
"""

import json
import logging
import sqlite3
import time
from collections.abc import Callable, Mapping
from concurrent.futures import BrokenExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from typing import Any

from . import runner, week_runner
from .runner import digest, open_work
from .season_model import SEASON_SEED

KEPT_SECONDS = 3600
"""How long an answered question stays on the queue."""


_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Spot:
    """One player who has a game this week."""

    player_id: int
    slots: tuple[int, ...]
    """The starting slots he may fill: the one he is locked in, or none for a
    player who cannot start."""

    projection: float
    locked: bool
    """He keeps his seat whether or not he plays."""

    ruled_out: bool = False
    """He does not start, whatever his chance to play."""


@dataclass(frozen=True)
class Side:
    team_id: int
    roster: tuple[Spot, ...]
    starters: tuple[int, ...] | None
    """Who starts unless he turns out not to play, or nothing to leave every seat to
    the managers' rules."""


@dataclass(frozen=True)
class Question:
    season: int
    league_id: int
    period: int
    seats: Mapping[int, int]
    side: Side
    opponent: Side
    search: bool
    """Also look for the likeliest choice `side` has at its next kickoff."""

    @classmethod
    def read(cls, text: str) -> "Question":
        data = json.loads(text)

        def side(one: dict[str, Any]) -> Side:
            named = one["starters"]
            return Side(
                one["team_id"],
                tuple(
                    Spot(**spot | {"slots": tuple(spot["slots"])})
                    for spot in one["roster"]
                ),
                None if named is None else tuple(named),
            )

        return cls(
            **data
            | {
                "seats": {int(slot): count for slot, count in data["seats"].items()},
                "side": side(data["side"]),
                "opponent": side(data["opponent"]),
            }
        )


@dataclass(frozen=True)
class Answer:
    runs: int
    """The fewest any game had."""

    result: Any


def lineup_kind(
    version: Callable[[], str],
    answer: Callable[[Question, int, float], tuple[int, Any] | None],
) -> runner.Kind:
    """`answer` takes the question, how many runs of every game it is to rest on,
    and when to stop, and gives nothing while there are more to draw. What it has
    drawn by then is for it to keep."""

    def advance(job: runner.Job, runs: int, deadline: float) -> runner.Slice:
        try:
            found = answer(Question.read(job.inputs), runs, deadline)
        except (ValueError, BrokenExecutor):
            raise
        except Exception as error:
            # Anything else would leave the job to be tried again.
            _logger.exception("lineup not judged")
            raise ValueError(f"{type(error).__name__}: {error}") from error
        if found is None:
            return runner.Slice(job.runs, "", "")
        return runner.Slice(found[0], "null", json.dumps(found[1]))

    return runner.Kind("lineup", version, advance)


def ask(question: Question, *, seconds: float) -> Answer:
    """Wait for an answer on the newest state of the games. A ValueError says why
    there is none."""
    week = week_runner.latest(question.season, question.league_id, question.period)
    if week is None:
        raise ValueError("this week's games have not been simulated yet")
    if week.failure is not None:
        raise ValueError(week.failure)
    model, now = week.model, time.time()
    with closing(open_work()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute(
            "DELETE FROM jobs WHERE kind='lineup' AND seen<? RETURNING id",
            (now - KEPT_SECONDS,),
        ).fetchall()
        db.executemany("DELETE FROM targets WHERE job=?", old)
        job = runner.enqueue(
            db,
            # The service alone can compute it, so the week's own version names it.
            runner.Kind("lineup", lambda: model, _elsewhere),
            # The games move on, so the same question later is another one.
            question=digest([asdict(question), now]),
            inputs=json.dumps(asdict(question)),
            seed=SEASON_SEED,
            seen=now,
            # A play leaves its game with few runs, and waiting for more would
            # outlast the gap to the next one.
            targets=[(week_runner.WEEK_CHANGED_RUNS, None, now + seconds)],
        )
    deadline = time.monotonic() + seconds
    while True:
        try:
            with closing(open_work(readonly=True)) as db:
                row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        except sqlite3.OperationalError as error:
            # The low byte is the error, and the rest only says which kind of lock.
            if error.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY:
                raise
        else:
            if row["failure"]:
                raise ValueError(row["failure"])
            if row["computed"]:
                return Answer(row["runs"], json.loads(row["answer"]))
        if time.monotonic() >= deadline:
            raise ValueError(
                f"the simulated games gave no answer within {seconds:.0f} seconds"
            )
        time.sleep(0.03)


def _elsewhere(job: runner.Job, runs: int, deadline: float) -> runner.Slice:
    raise NotImplementedError
