"""The last ESPN projection kept for a player, and when it replaced another.

Optional state, and the least of it that answers whether a figure has moved
since the system last looked. One row per player rather than one per week: a
value for a different scoring period replaces the one before it instead of
accumulating beside it, so nothing here becomes a history of what ESPN once
projected.
"""

import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path
from time import time

from .store import open_database

_MIGRATIONS = (
    (
        """
        CREATE TABLE projection_observations (
            season         INTEGER NOT NULL,
            league_id      INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            points         REAL NOT NULL,
            changed_at     REAL,
            PRIMARY KEY (season, league_id, player_id)
        ) WITHOUT ROWID
        """,
    ),
)


class SqliteProjectionObservations:
    """When each projection now in force was first seen here."""

    def __init__(
        self, connection: sqlite3.Connection, *, now: Callable[[], float] = time
    ) -> None:
        self._connection = connection
        self._now = now

    def observe(
        self,
        *,
        season: int,
        league_id: int,
        scoring_period: int,
        points: Mapping[int, float],
    ) -> None:
        """Keep each value that differs from the one last kept for that player.

        ESPN's full value is kept rather than the rounded one the reference
        renders, so a figure that moves by less than a tenth is a change and
        not a repeat.
        """
        now = self._now()
        self._connection.executemany(
            "INSERT INTO projection_observations"
            " (season, league_id, player_id, scoring_period, points, changed_at)"
            " VALUES (?, ?, ?, ?, ?, NULL)"
            " ON CONFLICT (season, league_id, player_id) DO UPDATE SET"
            " scoring_period = excluded.scoring_period,"
            " points = excluded.points,"
            " changed_at = CASE"
            "  WHEN scoring_period = excluded.scoring_period THEN ?"
            "  ELSE NULL END"
            " WHERE points != excluded.points"
            " OR scoring_period != excluded.scoring_period",
            [
                (season, league_id, player_id, scoring_period, value, now)
                for player_id, value in points.items()
            ],
        )

    def changed(
        self,
        *,
        season: int,
        league_id: int,
        scoring_period: int,
        points: Mapping[int, float],
    ) -> dict[int, float]:
        """When each figure passed in was first seen carrying that value.

        The moment belongs to the value it was recorded against, so a turn
        showing an earlier figure gets nothing rather than the newer figure's
        time. A player whose projection has only ever held one value has no
        such moment either, and neither has one whose row belongs to a week
        that has since passed.
        """
        if not points:
            return {}
        named = ", ".join("?" * len(points))
        rows = self._connection.execute(
            "SELECT player_id, points, changed_at FROM projection_observations"
            " WHERE season = ? AND league_id = ? AND scoring_period = ?"
            f" AND changed_at IS NOT NULL AND player_id IN ({named})",
            (season, league_id, scoring_period, *points),
        ).fetchall()
        return {
            int(player_id): float(at)
            for player_id, kept, at in rows
            if points[int(player_id)] == kept
        }

    def close(self) -> None:
        self._connection.close()


def open_projection_observations(
    path: Path, *, now: Callable[[], float] = time
) -> SqliteProjectionObservations:
    return SqliteProjectionObservations(open_database(path, _MIGRATIONS), now=now)
