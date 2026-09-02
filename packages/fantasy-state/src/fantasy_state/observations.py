"""What a source returned, and when it started returning it.

A document is kept where it differs from the one last kept for the same
request, so this holds the points at which a source changed its mind rather
than one row per fetch. Nothing here is revised, because the value of a figure
from week three is that week twelve cannot produce it again.

Nothing depends on it. It is capped, and eviction takes from whichever dataset
is using the most space, so a request that churns cannot crowd out the quiet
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
"""Bytes of file to keep. Measured against a season of ESPN reads this is
generous; it is here so that a source which starts changing every poll cannot
become the reason a disk fills."""

_COMPRESSION = 1
"""zlib's fastest. This runs on the event loop of an MCP child mid tool call,
where a large player pool costs 214ms at the default level against 26ms here,
and the third more space it takes is the resource there is slack in."""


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
        source: str,
        budget: int = BUDGET,
        now: Callable[[], float] = time,
    ) -> None:
        self._connection = connection
        self._source = source
        self._budget = budget
        self._now = now

    def record(self, *, dataset: str, request: str, document: str) -> None:
        """Keep `document` unless it is what this request last returned."""
        body = document.encode()
        digest = hashlib.sha256(body).hexdigest()
        if self._latest(dataset, request) == digest:
            return
        self._connection.execute(
            "INSERT INTO observations"
            " (source, dataset, request, observed_at, digest, body)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                self._source,
                dataset,
                request,
                self._now(),
                digest,
                zlib.compress(body, _COMPRESSION),
            ),
        )
        self._evict()

    def history(self, *, dataset: str, request: str) -> tuple[Observation, ...]:
        """Every document this request has returned, oldest first."""
        rows = self._connection.execute(
            "SELECT observed_at, body FROM observations"
            " WHERE source = ? AND dataset = ? AND request = ? ORDER BY rowid",
            (self._source, dataset, request),
        ).fetchall()
        return tuple(
            Observation(observed_at=at, document=zlib.decompress(body).decode())
            for at, body in rows
        )

    def close(self) -> None:
        self._connection.close()

    def _latest(self, dataset: str, request: str) -> str | None:
        row = self._connection.execute(
            "SELECT digest FROM observations"
            " WHERE source = ? AND dataset = ? AND request = ?"
            " ORDER BY rowid DESC LIMIT 1",
            (self._source, dataset, request),
        ).fetchone()
        return None if row is None else str(row[0])

    def _evict(self) -> None:
        while (over := self._stored() - self._budget) > 0:
            row = self._connection.execute(
                "SELECT source, dataset, AVG(LENGTH(body))"
                " FROM observations GROUP BY source, dataset"
                " ORDER BY SUM(LENGTH(body)) DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return
            source, dataset, average = row
            deleted = self._connection.execute(
                "DELETE FROM observations WHERE rowid IN ("
                "  SELECT rowid FROM observations"
                "  WHERE source = ? AND dataset = ? AND rowid NOT IN ("
                "    SELECT MAX(rowid) FROM observations"
                "    GROUP BY source, dataset, request)"
                "  ORDER BY rowid LIMIT ?)",
                (source, dataset, max(1, int(over // average) + 1)),
            ).rowcount
            if deleted == 0:
                # Everything left is the last thing its request returned, and
                # dropping one of those would make the next identical read look
                # like a change. Over budget is the better of the two.
                return

    def _stored(self) -> int:
        """What the file is using, counting the indexes and the request strings
        the rows carry rather than the documents alone.

        Pages rather than a sum over rows: this decides whether to evict on
        every stored document, and the writers include a process launched for
        one agent turn, which would never reach a check deferred to keep a scan
        off the read path.
        """
        pages, free, size = (
            self._connection.execute(f"PRAGMA {name}").fetchone()[0]
            for name in ("page_count", "freelist_count", "page_size")
        )
        return int((pages - free) * size)


def open_observations(
    path: Path,
    *,
    source: str,
    budget: int = BUDGET,
    now: Callable[[], float] = time,
) -> SqliteObservations:
    return SqliteObservations(
        open_database(path, _MIGRATIONS), source=source, budget=budget, now=now
    )
