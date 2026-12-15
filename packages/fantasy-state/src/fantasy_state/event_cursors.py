"""How far into the recorder's history each league's events have been
delivered.

A cursor is an attempt in the history, and everything up to it has been
announced or found to announce nothing. It advances once delivery has
acknowledged what came after it, so an event lost between detection and
delivery is offered again rather than skipped.
"""

import sqlite3
from pathlib import Path

from .durable import open_durable


class SqliteEventCursors:
    """A failure reaches the caller rather than being logged here. A cursor
    that could not be written has not advanced, and the check that could not
    write it is the thing that has to be retried."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def cursor(self, *, season: int, league_id: int) -> int | None:
        row = self._connection.execute(
            "SELECT attempt_id FROM event_cursors WHERE season = ? AND league_id = ?",
            (season, league_id),
        ).fetchone()
        return None if row is None else int(row[0])

    def advance(self, *, season: int, league_id: int, attempt_id: int) -> None:
        """The caller does this after what it covers has gone, never before."""
        self._connection.execute(
            "INSERT INTO event_cursors (season, league_id, attempt_id)"
            " VALUES (?, ?, ?) ON CONFLICT (season, league_id)"
            " DO UPDATE SET attempt_id = excluded.attempt_id",
            (season, league_id, attempt_id),
        )

    def close(self) -> None:
        self._connection.close()


def open_event_cursors(path: Path) -> SqliteEventCursors:
    return SqliteEventCursors(open_durable(path))
