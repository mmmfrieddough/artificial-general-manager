"""What the season model said about the league as it stood: each team's chance
of the playoffs, a bye, and the title, with when the league was read and the
version of the model.

A run is kept only where it says something the run in force before it does
not: other odds, another run count or seed, or another version of the model.
A kept run is never replaced, since it is what the model said then, which is
also what the agent saw. Nothing is capped: a cap would throw out the oldest
runs, which are the ones a question about the season needs.
"""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import groupby
from pathlib import Path
from typing import Any

from fantasy_engine import SeasonOdds, TeamOdds

from .store import open_database

MIGRATIONS = (
    (
        """
        CREATE TABLE runs (
            id        INTEGER PRIMARY KEY,
            season    INTEGER NOT NULL,
            league_id INTEGER NOT NULL,
            as_of     REAL NOT NULL,
            model     TEXT NOT NULL,
            runs      INTEGER NOT NULL,
            seed      INTEGER NOT NULL
        )
        """,
        "CREATE INDEX runs_league ON runs (season, league_id, as_of)",
        """
        CREATE TABLE odds (
            run_id   INTEGER NOT NULL,
            team_id  INTEGER NOT NULL,
            playoffs REAL NOT NULL,
            bye      REAL NOT NULL,
            title    REAL NOT NULL,
            PRIMARY KEY (run_id, team_id)
        ) WITHOUT ROWID
        """,
    ),
)

_SELECTED = (
    "SELECT r.id, r.as_of, r.model, r.runs, r.seed,"
    " o.team_id, o.playoffs, o.bye, o.title"
    " FROM runs r JOIN odds o ON o.run_id = r.id"
)


@dataclass(frozen=True, slots=True)
class KeptRun:
    as_of: datetime
    """When the league it ran on was read."""

    model: str
    odds: SeasonOdds
    """Each team's chance of the playoffs, a bye, and the title, and nothing
    finer."""


class SqliteModelRuns:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def record(
        self,
        *,
        season: int,
        league_id: int,
        as_of: datetime,
        model: str,
        odds: SeasonOdds,
    ) -> bool:
        """Keep a run unless the one in force at `as_of` says the same, and
        say whether it was kept."""
        # Under the write lock, so two processes keeping the same run keep it
        # once.
        self._connection.execute("BEGIN IMMEDIATE")
        with self._connection:
            last = self.at(season=season, league_id=league_id, as_of=as_of)
            if last is not None and _same(last, model, odds):
                return False
            cursor = self._connection.execute(
                "INSERT INTO runs (season, league_id, as_of, model, runs, seed)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (season, league_id, as_of.timestamp(), model, odds.runs, odds.seed),
            )
            self._connection.executemany(
                "INSERT INTO odds (run_id, team_id, playoffs, bye, title)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    (
                        cursor.lastrowid,
                        team.team_id,
                        team.playoffs,
                        team.bye,
                        team.title,
                    )
                    for team in odds.teams
                ),
            )
        return True

    def at(self, *, season: int, league_id: int, as_of: datetime) -> KeptRun | None:
        """The run in force at `as_of`: the last kept at or before it."""
        latest = self._connection.execute(
            "SELECT id FROM runs WHERE season = ? AND league_id = ? AND as_of <= ?"
            " ORDER BY as_of DESC, id DESC LIMIT 1",
            (season, league_id, as_of.timestamp()),
        ).fetchone()
        if latest is None:
            return None
        (run,) = _runs(
            self._connection.execute(
                f"{_SELECTED} WHERE r.id = ? ORDER BY o.team_id", (latest[0],)
            )
        )
        return run

    def between(
        self, *, season: int, league_id: int, since: datetime, until: datetime
    ) -> tuple[KeptRun, ...]:
        """The run in force at `since`, then each kept after it up to `until`,
        oldest first."""
        first = self.at(season=season, league_id=league_id, as_of=since)
        later = _runs(
            self._connection.execute(
                f"{_SELECTED} WHERE r.season = ? AND r.league_id = ?"
                " AND r.as_of > ? AND r.as_of <= ?"
                " ORDER BY r.as_of, r.id, o.team_id",
                (season, league_id, since.timestamp(), until.timestamp()),
            )
        )
        return (*(() if first is None else (first,)), *later)

    def close(self) -> None:
        self._connection.close()


def _same(run: KeptRun, model: str, odds: SeasonOdds) -> bool:
    return (run.model, run.odds.runs, run.odds.seed, _headline(run.odds)) == (
        model,
        odds.runs,
        odds.seed,
        _headline(odds),
    )


def _headline(odds: SeasonOdds) -> list[tuple[int, float, float, float]]:
    return sorted(
        (team.team_id, team.playoffs, team.bye, team.title) for team in odds.teams
    )


def _runs(rows: Iterable[tuple[Any, ...]]) -> tuple[KeptRun, ...]:
    return tuple(
        KeptRun(
            as_of=datetime.fromtimestamp(as_of, UTC),
            model=model,
            odds=SeasonOdds(
                runs=runs,
                seed=seed,
                teams=tuple(TeamOdds(*row[5:]) for row in teams),
            ),
        )
        for (_, as_of, model, runs, seed), teams in groupby(
            rows, key=lambda row: tuple(row[:5])
        )
    )


def open_model_runs_store(path: Path, *, readonly: bool = False) -> SqliteModelRuns:
    return SqliteModelRuns(open_database(path, MIGRATIONS, readonly=readonly))
