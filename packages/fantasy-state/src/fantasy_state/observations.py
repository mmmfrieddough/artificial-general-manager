"""What a source said, and when it started saying it.

A row is appended where the value differs from the one last recorded for the
same subject, so the table holds transitions rather than polls. Nothing here
expires or is revised.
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
    """One value, and the moment it was first seen carrying it.

    `observed_at` is part of the key, so a clock that hands out the same reading
    twice cannot record two different values for one subject.
    """

    observed_at: float
    value: str


class SqliteObservations:
    def __init__(
        self, connection: sqlite3.Connection, *, now: Callable[[], float] = time
    ) -> None:
        self._connection = connection
        self._now = now

    def record(self, *, kind: str, subject: str, value: Any) -> bool:
        """Append `value` unless it is what this subject already reads, and
        report whether it was.

        Serialising here rather than taking text is what makes two readings
        compare equal, so two callers cannot spell one value differently and
        turn the record into a poll trace.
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
