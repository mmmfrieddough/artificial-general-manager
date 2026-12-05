"""What the installation's recorder saw: every attempt each source made, and
each value a source gave, kept where it changed.

A value is kept with the attempt that first saw it, and every attempt is kept
whatever came of it, so `attempts` dates each value and shows when each source
was and was not read. Values are kept exactly as the source gave them, and
anything derived from them is worked out when they are read.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .store import open_database

POLL_INTERVAL = 300
"""Seconds between the recorder's polls, which is how closely a change is
dated. ESPN's batches land at any hour of any day, so no schedule would catch
them."""

TEMPLATE = "template"
"""The source reading ESPN's PPR league template, with no login: every
player's projections, details and ownership."""

RATINGS = "ratings"
"""The source reading the bound league's opponent ratings with the
installation's credentials."""

type Split = Literal["week", "season", "rest_of_season"]
WEEK: Split = "week"
SEASON: Split = "season"
"""ESPN's season projection, which totals the weeks still to come."""
REST_OF_SEASON: Split = "rest_of_season"
"""ESPN's own rest-of-season record."""

type Outcome = Literal["read", "not_due", "failed"]

MIGRATIONS = (
    (
        """
        CREATE TABLE attempts (
            id          INTEGER PRIMARY KEY,
            source      TEXT NOT NULL,
            started_at  REAL NOT NULL,
            finished_at REAL NOT NULL,
            outcome     TEXT NOT NULL,
            failure     TEXT,
            season      INTEGER,
            scope       TEXT,
            entries     INTEGER,
            changed     INTEGER
        )
        """,
        "CREATE INDEX attempts_source ON attempts (source, outcome, finished_at)",
        """
        CREATE TABLE projections (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            split      TEXT NOT NULL,
            week       INTEGER,
            stats      TEXT
        )
        """,
        """
        CREATE INDEX projections_player
            ON projections (season, player_id, split, week, attempt_id)
        """,
        """
        CREATE TABLE players (
            attempt_id     INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            name           TEXT,
            pro_team_id    INTEGER,
            position_id    INTEGER,
            eligible_slots TEXT,
            injury_status  TEXT,
            last_news_at   REAL
        )
        """,
        "CREATE INDEX players_player ON players (player_id, attempt_id)",
        """
        CREATE TABLE ownership (
            attempt_id INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            ownership  TEXT
        )
        """,
        "CREATE INDEX ownership_player ON ownership (player_id, attempt_id)",
        """
        CREATE TABLE ratings (
            attempt_id INTEGER NOT NULL,
            league_id  INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            ratings    TEXT
        )
        """,
    ),
)

TABLES: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "projections": (("season", "player_id", "split", "week"), ("stats",)),
    "players": (
        ("player_id",),
        (
            "name",
            "pro_team_id",
            "position_id",
            "eligible_slots",
            "injury_status",
            "last_news_at",
        ),
    ),
    "ownership": (("player_id",), ("ownership",)),
    "ratings": (("league_id", "season"), ("ratings",)),
}
"""Each table's key, and the values kept for it."""


@dataclass(frozen=True, slots=True)
class Fact:
    """One value a source gave for one key of a table. All nothing is the
    source giving nothing for it, such as a projection ESPN withdrew."""

    table: str
    key: tuple[Any, ...]
    values: tuple[Any, ...]


@dataclass(frozen=True, slots=True)
class ProjectionChange:
    player_id: int
    split: Split
    week: int | None
    """The week a weekly projection is for, and nothing for the others."""

    attempt_id: int
    seen_at: float
    """The read that first saw it, so it changed after the read before."""

    stats: Mapping[int, float] | None
    """The projected stat line by ESPN stat id, the same in every league, and
    nothing where ESPN withdrew the projection."""


@dataclass(frozen=True, slots=True)
class PlayerChange:
    player_id: int
    attempt_id: int
    seen_at: float
    season: int
    """The season of the read that saw it."""

    name: str | None
    pro_team_id: int | None
    position_id: int | None
    eligible_slots: tuple[int, ...]
    injury_status: str | None
    last_news_at: float | None


@dataclass(frozen=True, slots=True)
class SourceState:
    """Where one source stands, for the health check."""

    source: str
    latest: float
    """The latest attempt, whatever came of it."""

    last_read: float | None
    due_since: float | None
    """The first attempt since the source was last not due, and nothing while
    it is not due."""

    failure: str | None
    """What the latest attempt failed on, and nothing where it did not fail."""


class SqliteHistory:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._latest: dict[str, dict[tuple[Any, ...], tuple[Any, ...]]] = {}

    def _load(self) -> None:
        """What was kept last for each key, which a new read is compared
        against. Loaded on the first write, so a reader never pays for it."""
        if self._latest:
            return
        for table, (key, values) in TABLES.items():
            columns = ", ".join((*key, *values))
            self._latest[table] = {
                row[: len(key)]: row[len(key) :]
                for row in self._connection.execute(
                    f"SELECT {columns} FROM {table} ORDER BY attempt_id, rowid"
                )
            }

    def record_attempt(
        self,
        *,
        source: str,
        started_at: float,
        finished_at: float,
        outcome: Outcome,
        failure: str | None = None,
        season: int | None = None,
        scope: Mapping[str, Any] | None = None,
        entries: int | None = None,
        facts: Iterable[Fact] = (),
    ) -> int:
        """Keep the attempt, and each fact whose values differ from the last
        kept for its key, returning how many facts were kept. A key never seen
        compares as nothing, so one first seen with nothing keeps no row."""
        self._load()
        changed = [
            fact
            for fact in facts
            if self._latest[fact.table].get(fact.key, (None,) * len(fact.values))
            != fact.values
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            attempt_id = self._connection.execute(
                "INSERT INTO attempts (source, started_at, finished_at, outcome,"
                " failure, season, scope, entries, changed)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    source,
                    started_at,
                    finished_at,
                    outcome,
                    failure,
                    season,
                    None if scope is None else json.dumps(scope, sort_keys=True),
                    entries,
                    len(changed),
                ),
            ).lastrowid
            for fact in changed:
                key, values = TABLES[fact.table]
                columns = ("attempt_id", *key, *values)
                self._connection.execute(
                    f"INSERT INTO {fact.table} ({', '.join(columns)})"
                    f" VALUES ({', '.join('?' * len(columns))})",
                    (attempt_id, *fact.key, *fact.values),
                )
        for fact in changed:
            self._latest[fact.table][fact.key] = fact.values
        return len(changed)

    def projection_changes(
        self, *, season: int, player_ids: Iterable[int]
    ) -> tuple[ProjectionChange, ...]:
        """Each change kept for these players' projections this season, oldest
        first."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            ProjectionChange(
                player_id,
                split,
                week,
                attempt_id,
                seen_at,
                None
                if stats is None
                else {int(stat): value for stat, value in json.loads(stats).items()},
            )
            for player_id, split, week, attempt_id, seen_at, stats in (
                self._connection.execute(
                    "SELECT p.player_id, p.split, p.week, p.attempt_id,"
                    " a.finished_at, p.stats"
                    " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
                    f" WHERE p.season = ? AND p.player_id IN ({marks})"
                    " ORDER BY p.attempt_id, p.rowid",
                    (season, *wanted),
                )
            )
        )

    def player_changes(self, *, player_ids: Iterable[int]) -> tuple[PlayerChange, ...]:
        """Each change kept for these players' details, of every season, oldest
        first, since a detail kept in one season stands until it changes."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            PlayerChange(
                player_id,
                attempt_id,
                seen_at,
                season,
                name,
                pro_team_id,
                position_id,
                tuple(json.loads(eligible_slots or "[]")),
                injury_status,
                last_news_at,
            )
            for (
                player_id,
                attempt_id,
                seen_at,
                season,
                name,
                pro_team_id,
                position_id,
                eligible_slots,
                injury_status,
                last_news_at,
            ) in self._connection.execute(
                "SELECT p.player_id, p.attempt_id, a.finished_at, a.season, p.name,"
                " p.pro_team_id, p.position_id, p.eligible_slots, p.injury_status,"
                " p.last_news_at"
                " FROM players p JOIN attempts a ON a.id = p.attempt_id"
                f" WHERE p.player_id IN ({marks})"
                " ORDER BY p.attempt_id, p.rowid",
                wanted,
            )
        )

    def read_between(self, *, source: str, season: int) -> tuple[float, float] | None:
        """The first and the latest successful read this season, and nothing
        before one."""
        first, latest = self._connection.execute(
            "SELECT MIN(finished_at), MAX(finished_at) FROM attempts"
            " WHERE source = ? AND season = ? AND outcome = 'read'",
            (source, season),
        ).fetchone()
        return None if first is None else (first, latest)

    def gaps(
        self, *, source: str, season: int, longer_than: float
    ) -> tuple[tuple[float, float], ...]:
        """Each stretch this season longer than `longer_than` seconds between
        one successful read and the next, as the two reads' times. A change
        first seen at a stretch's end may have come at any point during it."""
        return tuple(
            (before, after)
            for before, after in self._connection.execute(
                "SELECT before, finished_at FROM ("
                " SELECT finished_at,"
                " LAG(finished_at) OVER (ORDER BY finished_at) AS before"
                " FROM attempts WHERE source = ? AND season = ? AND outcome = 'read')"
                " WHERE finished_at - before > ? ORDER BY finished_at",
                (source, season, longer_than),
            )
        )

    def sources(self) -> tuple[SourceState, ...]:
        """Where each source that has made an attempt stands."""
        states = []
        for source, latest, last_read, last_not_due in self._connection.execute(
            "SELECT source, MAX(finished_at),"
            " MAX(CASE WHEN outcome = 'read' THEN finished_at END),"
            " MAX(CASE WHEN outcome = 'not_due' THEN id END)"
            " FROM attempts GROUP BY source ORDER BY source"
        ).fetchall():
            outcome, failure = self._connection.execute(
                "SELECT outcome, failure FROM attempts WHERE source = ?"
                " ORDER BY id DESC LIMIT 1",
                (source,),
            ).fetchone()
            due_since = (
                None
                if outcome == "not_due"
                else self._connection.execute(
                    "SELECT MIN(finished_at) FROM attempts WHERE source = ? AND id > ?",
                    (source, last_not_due or 0),
                ).fetchone()[0]
            )
            states.append(SourceState(source, latest, last_read, due_since, failure))
        return tuple(states)

    def close(self) -> None:
        self._connection.close()


def open_history_store(path: Path, *, readonly: bool = False) -> SqliteHistory:
    return SqliteHistory(open_database(path, MIGRATIONS, readonly=readonly))
