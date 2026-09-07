"""The last ESPN projection kept for a player, and when it replaced another.

One row per player: a value for a new scoring period replaces the one before
it, so nothing here accumulates into a history of what ESPN once projected.
"""

import logging
import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path
from time import time

from .durable import open_durable

_logger = logging.getLogger(__name__)


class SqliteProjectionObservations:
    """When each projection now in force was first seen here.

    A file that cannot be written or read behaves as an empty one: no failure
    here reaches a caller.
    """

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

        The comparison is exact, so a move too small for the reference to
        render is still a move.
        """
        now = self._now()
        try:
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
        except sqlite3.Error as failure:
            _logger.warning("projection not kept", extra={"detail": str(failure)})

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
        time.
        """
        try:
            rows = self._connection.execute(
                "SELECT player_id, points, changed_at FROM projection_observations"
                " WHERE season = ? AND league_id = ? AND scoring_period = ?"
                " AND changed_at IS NOT NULL",
                (season, league_id, scoring_period),
            ).fetchall()
        except sqlite3.Error as failure:
            _logger.warning("projection moments unread", extra={"detail": str(failure)})
            return {}
        # A stored value is never null, so a player this turn is not showing
        # misses rather than matching.
        return {
            int(player_id): float(at)
            for player_id, kept, at in rows
            if points.get(int(player_id)) == kept
        }

    def close(self) -> None:
        self._connection.close()


def open_projection_observations(
    path: Path, *, now: Callable[[], float] = time
) -> SqliteProjectionObservations:
    return SqliteProjectionObservations(open_durable(path), now=now)
