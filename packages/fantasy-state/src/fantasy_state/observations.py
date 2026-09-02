"""What a source returned, and when it started returning it.

A document is kept where it differs from the one last kept for the same
request, so this holds the points at which a source changed its mind rather
than one row per fetch. Nothing here is revised, because the value of a figure
from week three is that week twelve cannot produce it again.

Nothing depends on it. It is capped, and eviction takes from whichever dataset
is using the most space, so a document that churns cannot crowd out the quiet
ones and no amount of churn can fill the disk.
"""

import hashlib
import sqlite3
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import time

from .store import open_database

BUDGET = 256 * 1024 * 1024
"""Bytes of stored documents to keep, compressed. Measured against a season of
ESPN reads this is generous; it is here so that a source which starts changing
every poll cannot become the reason a disk fills."""

_COMPRESSION = 6
"""zlib's own default, which turns ESPN's JSON into a fifth of itself."""

_MIGRATIONS = (
    (
        """
        CREATE TABLE observations (
            source      TEXT NOT NULL,
            dataset     TEXT NOT NULL,
            request     TEXT NOT NULL,
            observed_at REAL NOT NULL,
            digest      TEXT NOT NULL,
            body        BLOB NOT NULL
        )
        """,
        """
        CREATE INDEX observations_subject
            ON observations (source, dataset, request, observed_at)
        """,
    ),
)


@dataclass(frozen=True, slots=True)
class Observation:
    """One document, and the moment it was first seen."""

    observed_at: float
    document: str


class SqliteObservations:
    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        budget: int = BUDGET,
        now: Callable[[], float] = time,
    ) -> None:
        self._connection = connection
        self._budget = budget
        self._now = now

    def record(self, *, source: str, dataset: str, request: str, document: str) -> bool:
        """Keep `document` unless it is what this request last returned, and
        report whether it was kept."""
        digest = hashlib.sha256(document.encode()).hexdigest()
        if self._latest(source, dataset, request) == digest:
            return False
        self._connection.execute(
            "INSERT INTO observations"
            " (source, dataset, request, observed_at, digest, body)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                source,
                dataset,
                request,
                self._now(),
                digest,
                zlib.compress(document.encode(), _COMPRESSION),
            ),
        )
        self._evict()
        return True

    def history(
        self, *, source: str, dataset: str, request: str
    ) -> tuple[Observation, ...]:
        """Every document this request has returned, oldest first."""
        rows = self._connection.execute(
            "SELECT observed_at, body FROM observations"
            " WHERE source = ? AND dataset = ? AND request = ? ORDER BY observed_at",
            (source, dataset, request),
        ).fetchall()
        return tuple(
            Observation(observed_at=at, document=zlib.decompress(body).decode())
            for at, body in rows
        )

    def close(self) -> None:
        self._connection.close()

    def _latest(self, source: str, dataset: str, request: str) -> str | None:
        row = self._connection.execute(
            "SELECT digest FROM observations"
            " WHERE source = ? AND dataset = ? AND request = ?"
            " ORDER BY observed_at DESC LIMIT 1",
            (source, dataset, request),
        ).fetchone()
        return None if row is None else str(row[0])

    def _evict(self) -> None:
        while (over := self._stored() - self._budget) > 0:
            row = self._connection.execute(
                "SELECT dataset, SUM(LENGTH(body)), AVG(LENGTH(body))"
                " FROM observations GROUP BY dataset ORDER BY 2 DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return
            dataset, _, average = row
            self._connection.execute(
                "DELETE FROM observations WHERE rowid IN ("
                " SELECT rowid FROM observations WHERE dataset = ?"
                " ORDER BY observed_at LIMIT ?)",
                (dataset, max(1, int(over // average) + 1)),
            )

    def _stored(self) -> int:
        return int(
            self._connection.execute(
                "SELECT COALESCE(SUM(LENGTH(body)), 0) FROM observations"
            ).fetchone()[0]
        )


def open_observations(
    path: Path, *, budget: int = BUDGET, now: Callable[[], float] = time
) -> SqliteObservations:
    return SqliteObservations(open_database(path, _MIGRATIONS), budget=budget, now=now)
