"""How far each event source has been delivered.

A source is established the first time it is read, taking whatever is already
there as its starting point: a league's history is not replayed at the owner
just because the service was restarted. After that a subject is recorded once
delivery has acknowledged it, so an event lost between detection and delivery
is offered again rather than skipped.

Nothing here knows which sources exist. A source is a name its reader chooses.
"""

import sqlite3
from collections.abc import Callable, Iterable
from pathlib import Path
from time import time

from .durable import open_durable


class SqliteEventCheckpoints:
    """What each source has already delivered.

    A failure reaches the caller rather than being logged here. A checkpoint
    that could not be written has not advanced, and the poll that could not
    write it is the thing that has to be retried.
    """

    def __init__(
        self, connection: sqlite3.Connection, *, now: Callable[[], float] = time
    ) -> None:
        self._connection = connection
        self._now = now

    def established(self, source: str) -> bool:
        """Whether this source has ever been read here."""
        return (
            self._connection.execute(
                "SELECT 1 FROM event_sources WHERE source = ?", (source,)
            ).fetchone()
            is not None
        )

    def establish(self, source: str, subjects: Iterable[str]) -> None:
        """Adopt `subjects` as the starting point, delivering none of them.

        One transaction, because a source marked established without its
        subjects would announce every one of them on the next poll.
        """
        now = self._now()
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.execute(
                "INSERT OR REPLACE INTO event_sources (source, established_at)"
                " VALUES (?, ?)",
                (source, now),
            )
            self._connection.executemany(
                "INSERT OR IGNORE INTO event_checkpoints"
                " (source, subject, recorded_at) VALUES (?, ?, ?)",
                [(source, subject, now) for subject in subjects],
            )

    def delivered(self, source: str) -> set[str]:
        """Every subject this source has already delivered."""
        return {
            row[0]
            for row in self._connection.execute(
                "SELECT subject FROM event_checkpoints WHERE source = ?", (source,)
            )
        }

    def record(self, source: str, subject: str) -> None:
        """Mark one subject delivered. The caller does this after it has gone,
        never before."""
        self._connection.execute(
            "INSERT OR IGNORE INTO event_checkpoints (source, subject, recorded_at)"
            " VALUES (?, ?, ?)",
            (source, subject, self._now()),
        )

    def close(self) -> None:
        self._connection.close()


def open_event_checkpoints(
    path: Path, *, now: Callable[[], float] = time
) -> SqliteEventCheckpoints:
    return SqliteEventCheckpoints(open_durable(path), now=now)
