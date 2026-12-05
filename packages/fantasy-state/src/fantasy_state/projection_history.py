"""Every change ESPN has made to each player's projections and injury status,
as the installation's recorder saw it.

The tables are the standalone recorder's, unchanged, so a record it kept opens
here as it is.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .store import open_database

POLL_INTERVAL = 300
"""Seconds between the recorder's polls, which is how closely a change is
dated. ESPN's batches land at any hour of any day, so no schedule would catch
them."""

REST_OF_SEASON = 0
"""The scoring period ESPN files its rest-of-season projection under, and the
one it is recorded under here."""

SEASON = -1
"""Where the season projection is recorded. ESPN files it under period 0 too,
so it needs a key of its own."""

MIGRATIONS = (
    (
        # `IF NOT EXISTS`, so a record the standalone recorder kept is adopted.
        """
        CREATE TABLE IF NOT EXISTS polls (
            polled_at      REAL NOT NULL,
            season         INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            players        INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS projections (
            seen_at        REAL NOT NULL,
            season         INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            points         REAL,
            pro_team_id    INTEGER,
            stats          TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS statuses (
            seen_at        REAL NOT NULL,
            season         INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            injury_status  TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ratings (
            seen_at        REAL NOT NULL,
            season         INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            ratings        TEXT NOT NULL
        )
        """,
        """
        CREATE INDEX projections_player
            ON projections (season, player_id, scoring_period, seen_at)
        """,
        "CREATE INDEX statuses_player ON statuses (season, player_id, seen_at)",
        # The ratings are a read of their own, which can fail while the
        # template's succeeds, so `polls` does not vouch for them.
        """
        CREATE TABLE ratings_polls (
            polled_at      REAL NOT NULL,
            season         INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL
        )
        """,
        "CREATE INDEX polls_season ON polls (season, polled_at)",
    ),
)

type Line = tuple[int | None, float | None, str | None]
"""A player's NFL team, projected points, and projected stat components as
JSON, at one read. Nothing for points and stats is no projection."""


@dataclass(frozen=True, slots=True)
class ProjectionChange:
    player_id: int
    scoring_period: int
    """A week, or `SEASON` or `REST_OF_SEASON`."""

    seen_at: float
    """The poll that first saw it, so it changed after the poll before."""

    stats: Mapping[int, float] | None
    """The projected stat line by ESPN stat id, the same in every league, and
    nothing where ESPN withdrew the projection."""


@dataclass(frozen=True, slots=True)
class StatusChange:
    player_id: int
    seen_at: float
    status: str | None
    """ESPN's `injuryStatus`, and nothing where it carries none."""


class SqliteProjectionHistory:
    """A row per period polled, which shows when nothing changed, and a row
    only where a projection, a status or the ratings changed."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._latest: dict[tuple[int, int, int], tuple[float | None, str | None]] = {}
        self._statuses: dict[tuple[int, int], str | None] = {}
        self._ratings: dict[tuple[int, int], str] = {}
        self._loaded = False

    def _load(self) -> None:
        """What was kept last, which a new read is compared against. Loaded on
        the first write, so a reader never pays for it."""
        if self._loaded:
            return
        self._latest = {
            (season, period, player_id): (points, stats)
            for season, period, player_id, points, stats in self._connection.execute(
                "SELECT season, scoring_period, player_id, points, stats"
                " FROM projections ORDER BY rowid"
            )
        }
        self._statuses = {
            (season, player_id): status
            for season, player_id, status in self._connection.execute(
                "SELECT season, player_id, injury_status FROM statuses ORDER BY rowid"
            )
        }
        self._ratings = {
            (season, period): ratings
            for season, period, ratings in self._connection.execute(
                "SELECT season, scoring_period, ratings FROM ratings ORDER BY rowid"
            )
        }
        self._loaded = True

    def record(
        self,
        *,
        season: int,
        scoring_period: int,
        lines: Mapping[int, Line],
        at: float,
    ) -> int:
        """Keep the poll, and each line whose points or stats differ from the
        last one kept, returning how many lines were kept."""
        self._load()
        # The team is stored with a change but never makes one, and an unseen
        # player compares as no projection, so one first seen unprojected keeps
        # no row.
        changed = [
            (player_id, line)
            for player_id, line in lines.items()
            if self._latest.get((season, scoring_period, player_id), (None, None))
            != line[1:]
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO projections (seen_at, season, scoring_period,"
                " player_id, points, pro_team_id, stats)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (at, season, scoring_period, player_id, points, team, stats)
                    for player_id, (team, points, stats) in changed
                ],
            )
            self._connection.execute(
                "INSERT INTO polls (polled_at, season, scoring_period, players)"
                " VALUES (?, ?, ?, ?)",
                (at, season, scoring_period, len(lines)),
            )
        for player_id, line in changed:
            self._latest[(season, scoring_period, player_id)] = line[1:]
        return len(changed)

    def record_statuses(
        self, *, season: int, statuses: Mapping[int, str | None], at: float
    ) -> int:
        self._load()
        changed = [
            (player_id, status)
            for player_id, status in statuses.items()
            if self._statuses.get((season, player_id)) != status
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO statuses (seen_at, season, player_id, injury_status)"
                " VALUES (?, ?, ?, ?)",
                [(at, season, player_id, status) for player_id, status in changed],
            )
        for player_id, status in changed:
            self._statuses[(season, player_id)] = status
        return len(changed)

    def record_ratings(
        self, *, season: int, scoring_period: int, ratings: str, at: float
    ) -> bool:
        """Keep the read, and the ratings where they differ from the last kept,
        returning whether they did."""
        self._load()
        changed = self._ratings.get((season, scoring_period)) != ratings
        with self._connection:
            self._connection.execute("BEGIN")
            if changed:
                self._connection.execute(
                    "INSERT INTO ratings (seen_at, season, scoring_period, ratings)"
                    " VALUES (?, ?, ?, ?)",
                    (at, season, scoring_period, ratings),
                )
            self._connection.execute(
                "INSERT INTO ratings_polls (polled_at, season, scoring_period)"
                " VALUES (?, ?, ?)",
                (at, season, scoring_period),
            )
        if changed:
            self._ratings[(season, scoring_period)] = ratings
        return changed

    def projection_changes(
        self, *, season: int, player_ids: Iterable[int]
    ) -> tuple[ProjectionChange, ...]:
        """Each change kept for these players this season, oldest first."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            ProjectionChange(
                player_id,
                period,
                seen_at,
                None
                if stats is None
                else {int(stat): value for stat, value in json.loads(stats).items()},
            )
            for player_id, period, seen_at, stats in self._connection.execute(
                "SELECT player_id, scoring_period, seen_at, stats FROM projections"
                f" WHERE season = ? AND player_id IN ({marks})"
                # The standalone recorder's first polls kept points without the
                # stat line behind them, which no league's rules can score.
                " AND (points IS NULL) = (stats IS NULL)"
                " ORDER BY seen_at, rowid",
                (season, *wanted),
            )
        )

    def status_changes(
        self, *, season: int, player_ids: Iterable[int]
    ) -> tuple[StatusChange, ...]:
        """Each change of injury status kept for these players this season,
        oldest first."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            StatusChange(player_id, seen_at, status)
            for player_id, seen_at, status in self._connection.execute(
                "SELECT player_id, seen_at, injury_status FROM statuses"
                f" WHERE season = ? AND player_id IN ({marks})"
                " ORDER BY seen_at, rowid",
                (season, *wanted),
            )
        )

    def polled_between(self, *, season: int) -> tuple[float, float] | None:
        """The first and the latest poll this season, and nothing before one."""
        first, latest = self._connection.execute(
            "SELECT MIN(polled_at), MAX(polled_at) FROM polls WHERE season = ?",
            (season,),
        ).fetchone()
        return None if first is None else (first, latest)

    def last_polled(self) -> float | None:
        """The latest poll of any season."""
        latest: float | None = self._connection.execute(
            "SELECT MAX(polled_at) FROM polls"
        ).fetchone()[0]
        return latest

    def last_rated(self) -> float | None:
        """The latest read of the league's ratings, of any season."""
        latest: float | None = self._connection.execute(
            "SELECT MAX(polled_at) FROM ratings_polls"
        ).fetchone()[0]
        return latest

    def gaps(
        self, *, season: int, longer_than: float
    ) -> tuple[tuple[float, float], ...]:
        """Each stretch this season longer than `longer_than` seconds between
        one poll and the next, as the two polls' times. A change first seen at
        a stretch's end may have come at any point during it."""
        return tuple(
            (before, after)
            for before, after in self._connection.execute(
                "SELECT before, polled_at FROM ("
                " SELECT polled_at, LAG(polled_at) OVER (ORDER BY polled_at) AS before"
                " FROM polls WHERE season = ?)"
                " WHERE polled_at - before > ? ORDER BY polled_at",
                (season, longer_than),
            )
        )

    def close(self) -> None:
        self._connection.close()


def open_projection_history_store(
    path: Path, *, readonly: bool = False
) -> SqliteProjectionHistory:
    return SqliteProjectionHistory(open_database(path, MIGRATIONS, readonly=readonly))
