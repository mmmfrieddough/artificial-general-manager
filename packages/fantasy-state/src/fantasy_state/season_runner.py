"""Requests for the same season inputs share a stream of draws.
Each target preserves an answer as the stream advances past it."""

import hashlib
import json
import sqlite3
import time
from collections.abc import Sequence
from contextlib import closing
from dataclasses import asdict, dataclass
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

from .installation import model_runs_path
from .model_version import model_version
from .season_model import SEASON_RUNS, SEASON_SEED
from .store import UnknownSchema, open_database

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
)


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
            Result(**dict(row, winner=Winner(row["winner"]))) for row in data[key]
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


def _digest(parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _open(*, readonly: bool = False) -> sqlite3.Connection:
    path = model_runs_path().with_suffix(".work.sqlite3")
    db = open_database(path, _MIGRATIONS, readonly=readonly)
    db.row_factory = sqlite3.Row
    if readonly:
        db.execute("PRAGMA busy_timeout=0")
    return db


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
    question = _digest([season, league, overrides, second is not None, seed, detail])
    inputs = json.dumps(
        [_encode(first)] + ([_encode(second)] if second else []), sort_keys=True
    )
    model = model_version()
    job = _digest([question, model, inputs])
    # Keep the first observation on the estimate. The most recent sighting
    # decides which job to resume if a league returns to an earlier state.
    seen = observed.timestamp()
    with closing(_open()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """
            INSERT INTO jobs(id, question, model, inputs, seed, detail, observed, seen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET seen=max(seen, excluded.seen), failure=NULL
        """,
            (job, question, model, inputs, str(seed), detail, seen, seen),
        )
        due = needed.timestamp() if needed else None
        targets = [runs]
        # The first call can be a large manual request. Preserve the exact
        # default prefix for the permanent series before crossing it.
        if (
            not overrides
            and second is None
            and seed == SEASON_SEED
            and not detail
            and runs > SEASON_RUNS
        ):
            targets.append(SEASON_RUNS)
        db.executemany(
            """
            INSERT INTO targets(job, runs, needed, waiting)
            SELECT id, ?, ?, ? FROM jobs WHERE id=? AND runs < ?
            ON CONFLICT(job,runs) DO UPDATE SET
              needed=coalesce(min(needed, excluded.needed), needed, excluded.needed),
              waiting=coalesce(max(waiting, excluded.waiting), waiting, excluded.waiting)
        """,
            (
                (
                    target,
                    due if target == runs else None,
                    waiting if target == runs else None,
                    job,
                    target,
                )
                for target in targets
            ),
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
    with closing(_open()) as db:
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
    with closing(_open(readonly=True)) as db:
        db.execute("BEGIN")
        return _read(db, job, runs)


def baseline(season: int, league: int, attempt: int) -> tuple[Progress | None, bool]:
    """The flag says whether the estimate applies to this recorder attempt."""
    with closing(_open(readonly=True)) as db:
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
        with closing(_open(readonly=True)) as db:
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


def _claim(db: sqlite3.Connection) -> sqlite3.Row | None:
    now = time.time()
    with db:
        db.execute("BEGIN IMMEDIATE")
        row: sqlite3.Row | None = db.execute(
            """
            SELECT j.*, min(t.runs) stop FROM jobs j JOIN targets t ON t.job=j.id
            WHERE j.model=? AND j.failure IS NULL AND t.answer IS NULL
              AND (j.claimed IS NULL OR j.claimed<?)
              AND NOT EXISTS(SELECT 1 FROM jobs newer WHERE newer.question=j.question AND newer.seen>j.seen)
            GROUP BY j.id
            ORDER BY min(t.needed) IS NULL, min(t.needed), coalesce(max(t.waiting)>?,0) DESC,
                     j.seen DESC LIMIT 1
        """,
            (model_version(), now - 30, now),
        ).fetchone()
        if row:
            db.execute("UPDATE jobs SET claimed=? WHERE id=?", (now, row["id"]))
        return row


def work(*, deadline: float | None = None) -> bool:
    """Run one slice outside the write transaction. If a lease expires,
    only the first worker to advance the saved run count can commit."""
    with closing(_open()) as db:
        row = _claim(db)
        if row is None:
            return False
        try:
            seasons = [_decode(item) for item in json.loads(row["inputs"])]
            trials = SeasonTrials(
                *seasons,
                seed=int(row["seed"]),
                detail=bool(row["detail"]),
                saved=row["counts"],
            )
            limit = time.monotonic() + 0.25
            trials.advance(
                min(row["stop"], row["runs"] + 500),
                deadline=limit if deadline is None else min(limit, deadline),
            )
            estimate = trials.odds() if len(seasons) == 1 else trials.comparison()
            counts = trials.save()
            answer = json.dumps(asdict(estimate))
        except ValueError as error:
            db.execute(
                "UPDATE jobs SET failure=?, claimed=NULL WHERE id=? AND runs=?",
                (str(error), row["id"], row["runs"]),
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
                (estimate.runs, counts, answer, computed, row["id"], row["runs"]),
            ).rowcount:
                db.execute(
                    """
                    UPDATE targets SET answer=?, computed=?
                    WHERE job=? AND runs>? AND runs<=?
                """,
                    (answer, computed, row["id"], row["runs"], estimate.runs),
                )
    return True


def wait(job: str, runs: int, deadline: float) -> Progress:
    """Work on the shared queue while waiting, even if the service is down.
    The deadline uses the monotonic clock."""
    while True:
        found = progress(job, runs)
        estimate = found.current.estimate
        if (
            not found.continuing
            or (estimate and estimate.runs >= runs)
            or time.monotonic() >= deadline
        ):
            return found
        if not work(deadline=deadline):
            time.sleep(0.03)
