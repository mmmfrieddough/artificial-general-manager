"""What a source said, and when it started saying it.

A row is appended where the value differs from the one last recorded for the
same subject, so the table holds transitions rather than polls. Nothing here
expires or is revised: a figure that stood in week three cannot be read back
out of week twelve, which is the whole reason it is kept.

Its own file rather than a table beside the read cache, because the cache is
disposable and this is not.
"""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import time
from typing import Any

from .store import open_database

_MIGRATIONS = (
    (
        """
        CREATE TABLE observations (
            kind        TEXT NOT NULL,
            subject     TEXT NOT NULL,
            observed_at REAL NOT NULL,
            value       TEXT NOT NULL,
            PRIMARY KEY (kind, subject, observed_at)
        ) WITHOUT ROWID
        """,
    ),
)


@dataclass(frozen=True, slots=True)
class Observation:
    """One value, and the moment it was first seen carrying it."""

    observed_at: float
    value: str


class SqliteObservations:
    """Recorded transitions, keyed by what they are about."""

    def __init__(
        self, connection: sqlite3.Connection, *, now: Callable[[], float] = time
    ) -> None:
        self._connection = connection
        self._now = now

    def record(self, *, kind: str, subject: str, value: Any) -> bool:
        """Append `value` unless it is what this subject already reads.

        The text is written here rather than by the caller, because whether two
        readings compare equal is what makes this a record of transitions
        rather than of polls, and two writers spelling one value differently
        would end that quietly.

        Reports whether anything was appended, so a caller can say how much of
        what it read was new.
        """
        written = _text(value)
        if self._latest(kind, subject) == written:
            return False
        self._connection.execute(
            "INSERT INTO observations (kind, subject, observed_at, value)"
            " VALUES (?, ?, ?, ?)",
            (kind, subject, self._now(), written),
        )
        return True

    def history(self, *, kind: str, subject: str) -> tuple[Observation, ...]:
        """Every value this subject has held, oldest first."""
        rows = self._connection.execute(
            "SELECT observed_at, value FROM observations"
            " WHERE kind = ? AND subject = ? ORDER BY observed_at",
            (kind, subject),
        ).fetchall()
        return tuple(Observation(observed_at=at, value=value) for at, value in rows)

    def close(self) -> None:
        self._connection.close()

    def _latest(self, kind: str, subject: str) -> str | None:
        row = self._connection.execute(
            "SELECT value FROM observations WHERE kind = ? AND subject = ?"
            " ORDER BY observed_at DESC LIMIT 1",
            (kind, subject),
        ).fetchone()
        return None if row is None else str(row[0])


def _text(value: Any) -> str:
    """One value's stable text. A mapping ESPN sent in a different key order is
    the same reading, and anything the encoder does not know becomes what it
    prints rather than a failed poll."""
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def open_observations(
    path: Path, *, now: Callable[[], float] = time
) -> SqliteObservations:
    return SqliteObservations(open_database(path, _MIGRATIONS), now=now)
