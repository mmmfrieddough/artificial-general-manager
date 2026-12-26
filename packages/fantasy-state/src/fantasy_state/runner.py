"""One saved queue for every simulation that runs outside a turn.

A job plays numbered runs of one question on one state, a slice at a time. What
a slice computes belongs to the job's kind.
"""

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass

from .installation import model_runs_path
from .store import open_database

SLICE_SECONDS = 0.25
LEASE_SECONDS = 30
URGENT_SECONDS = 15 * 60
"""How close to when it is needed a requested run goes ahead of the live week.
One running late still does, until it is this late."""

_MIGRATIONS = (
    (
        """CREATE TABLE jobs (
        id TEXT PRIMARY KEY, question TEXT NOT NULL, model TEXT NOT NULL,
        inputs TEXT NOT NULL, seed TEXT NOT NULL, detail INTEGER NOT NULL,
        observed REAL NOT NULL, seen REAL NOT NULL,
        runs INTEGER NOT NULL DEFAULT 0, counts TEXT, answer TEXT, computed REAL,
        claimed REAL, failure TEXT
    )""",
        "CREATE INDEX latest ON jobs(question, seen)",
        """CREATE TABLE targets (
        job TEXT NOT NULL, runs INTEGER NOT NULL, answer TEXT, computed REAL,
        needed REAL, waiting REAL, PRIMARY KEY(job, runs)
    )""",
        "CREATE INDEX pending ON targets(job, runs) WHERE answer IS NULL",
        """CREATE TABLE baseline (
        season INTEGER, league INTEGER, attempt INTEGER, job TEXT, failure TEXT,
        PRIMARY KEY(season, league)
    )""",
    ),
    ("ALTER TABLE jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'season'",),
)


@dataclass(frozen=True)
class Job:
    inputs: str
    seed: int
    detail: bool
    runs: int
    """How many runs earlier slices finished."""

    saved: str | None
    """What the last slice left for the next, or none before the first."""


@dataclass(frozen=True)
class Slice:
    runs: int
    """How many runs are finished in all, this slice's included. Where that is no
    more than before, nothing else here is kept."""

    saved: str
    answer: str


@dataclass(frozen=True)
class Kind:
    name: str
    version: Callable[[], str]
    advance: Callable[[Job, int, float], Slice]
    """Carry a job on toward a run count, stopping at a reading of
    `time.monotonic()` once some of the work is done. Every call has to bring
    the next run closer, or the job is never finished. A ValueError says the
    job cannot be computed, and ends it."""


def digest(parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def open_work(*, readonly: bool = False) -> sqlite3.Connection:
    path = model_runs_path().with_suffix(".work.sqlite3")
    db = open_database(path, _MIGRATIONS, readonly=readonly)
    db.row_factory = sqlite3.Row
    if readonly:
        # SQLite locks the file for a moment while its last connection closes.
        db.execute("PRAGMA busy_timeout=100")
    return db


def enqueue(
    db: sqlite3.Connection,
    kind: Kind,
    *,
    question: str,
    inputs: str,
    seed: int,
    seen: float,
    targets: Iterable[tuple[int, float | None, float | None]],
    detail: bool = False,
) -> str:
    """Join the job for this question on these inputs, or add it. Each target is
    a run count, when it is needed by, and until when a caller is waiting. Asked
    for again, a target keeps the earlier need unless that one has passed."""
    model = kind.version()
    job = digest([question, model, inputs])
    # Keep the first observation on the estimate. The most recent sighting
    # decides which job to resume if a league returns to an earlier state.
    db.execute(
        """
        INSERT INTO jobs(id, kind, question, model, inputs, seed, detail, observed, seen)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET seen=max(seen, excluded.seen), failure=NULL
    """,
        (job, kind.name, question, model, inputs, str(seed), detail, seen, seen),
    )
    db.executemany(
        """
        INSERT INTO targets(job, runs, needed, waiting)
        SELECT id, ?, ?, ? FROM jobs WHERE id=? AND runs < ?
        ON CONFLICT(job,runs) DO UPDATE SET
          needed=CASE WHEN needed<? THEN coalesce(excluded.needed, needed)
            ELSE coalesce(min(needed, excluded.needed), needed, excluded.needed) END,
          waiting=coalesce(max(waiting, excluded.waiting), waiting, excluded.waiting)
    """,
        (
            (runs, needed, waiting, job, runs, time.time())
            for runs, needed, waiting in targets
        ),
    )
    return job


def _claim(db: sqlite3.Connection, kinds: Sequence[Kind]) -> sqlite3.Row | None:
    """Take the job that matters most: a requested run that is due or waited on,
    then the live week until it has an answer, then other requested runs, then the
    background odds, and last the rest of the live week.

    A job whose question has a newer state is passed over, however far it got,
    so a slice is the longest a new state waits behind an old one. Two states of
    a week can carry the same time, and the later arrival is then the newer."""
    now = time.time()
    versions = ",".join("(?,?)" for _ in kinds)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row: sqlite3.Row | None = db.execute(
            f"""
            SELECT j.*, min(t.runs) stop FROM jobs j JOIN targets t ON t.job=j.id
            WHERE (j.kind, j.model) IN (VALUES {versions})
              AND j.failure IS NULL AND t.answer IS NULL
              AND (j.claimed IS NULL OR j.claimed<?)
              AND NOT EXISTS(SELECT 1 FROM jobs newer WHERE newer.question=j.question
                AND newer.seen>=j.seen AND (newer.seen>j.seen
                  OR j.kind='week' AND newer.seen=j.seen AND newer.rowid>j.rowid))
            GROUP BY j.id
            ORDER BY CASE
                       WHEN max(t.needed BETWEEN ? AND ?) OR max(t.waiting)>? THEN 0
                       WHEN j.kind='week' AND NOT EXISTS(SELECT 1 FROM targets
                         WHERE job=j.id AND answer IS NOT NULL) THEN 1
                       WHEN j.kind='week' THEN 4
                       WHEN max(t.needed) IS NOT NULL OR max(t.waiting) IS NOT NULL THEN 2
                       ELSE 3 END,
                     min(t.needed) IS NULL, min(t.needed), coalesce(max(t.waiting)>?,0) DESC,
                     j.seen DESC LIMIT 1
        """,
            (
                *(part for kind in kinds for part in (kind.name, kind.version())),
                now - LEASE_SECONDS,
                now - URGENT_SECONDS,
                now + URGENT_SECONDS,
                now,
                now,
            ),
        ).fetchone()
        if row:
            db.execute("UPDATE jobs SET claimed=? WHERE id=?", (now, row["id"]))
        return row


def work(kinds: Sequence[Kind], *, deadline: float | None = None) -> bool:
    """Run one slice outside the write transaction. If a lease expires,
    only the first worker to advance the saved run count can commit."""
    with closing(open_work()) as db:
        row = _claim(db, kinds)
        if row is None:
            return False
        kind = next(kind for kind in kinds if kind.name == row["kind"])
        limit = time.monotonic() + SLICE_SECONDS
        try:
            done = kind.advance(
                Job(
                    row["inputs"],
                    int(row["seed"]),
                    bool(row["detail"]),
                    row["runs"],
                    row["counts"],
                ),
                row["stop"],
                limit if deadline is None else min(limit, deadline),
            )
        except ValueError as error:
            db.execute(
                "UPDATE jobs SET failure=?, claimed=NULL WHERE id=? AND runs=?",
                (str(error), row["id"], row["runs"]),
            )
            return True
        if done.runs == row["runs"]:
            db.execute(
                "UPDATE jobs SET claimed=NULL WHERE id=? AND runs=?",
                (row["id"], row["runs"]),
            )
            return True
        with db:
            db.execute("BEGIN IMMEDIATE")
            computed = time.time()
            if db.execute(
                """
                UPDATE jobs SET runs=?, counts=?, answer=?, computed=?, claimed=NULL
                WHERE id=? AND runs=?
            """,
                (done.runs, done.saved, done.answer, computed, row["id"], row["runs"]),
            ).rowcount:
                db.execute(
                    """
                    UPDATE targets SET answer=?, computed=?
                    WHERE job=? AND runs>? AND runs<=?
                """,
                    (done.answer, computed, row["id"], row["runs"], done.runs),
                )
    return True
