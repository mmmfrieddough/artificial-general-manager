"""Records when ESPN changes each player's weekly projection.

The record is for the owner's own analysis: nothing the agent reads carries it.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from time import time

from espn_fantasy import LAST_PROJECTED_WEEK, read_league, read_players
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    NotConfigured,
    UnknownSchema,
    projection_log_path,
    read_credentials,
    read_installation,
)
from fantasy_state.store import open_database
from fantasy_telemetry import configure, log_file

SERVICE = "projection-log"

POLL_INTERVAL = 300.0
"""Seconds between polls, which is how precisely a change can be placed."""

WEEKS = 3
"""The current week and the two after it."""

FRESH = 0.0

MIGRATIONS = (
    (
        # A row per week read, so a change is placed between two known polls
        # and a gap in polling is not mistaken for a projection holding still.
        """
        CREATE TABLE polls (
            polled_at      REAL NOT NULL,
            season         INTEGER NOT NULL,
            league_id      INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            players        INTEGER NOT NULL
        )
        """,
        # A row only where a player's projection for a week differs from the
        # last one kept for it. Null is a projection ESPN withdrew.
        """
        CREATE TABLE projections (
            seen_at        REAL NOT NULL,
            season         INTEGER NOT NULL,
            league_id      INTEGER NOT NULL,
            scoring_period INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            points         REAL
        )
        """,
    ),
)

type Key = tuple[int, int, int, int]

_logger = logging.getLogger(__name__)


class ProjectionLog:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._latest: dict[Key, float | None] = {
            (season, league_id, period, player_id): points
            for season, league_id, period, player_id, points in connection.execute(
                "SELECT season, league_id, scoring_period, player_id, points"
                " FROM projections ORDER BY rowid"
            )
        }

    def record(
        self,
        *,
        season: int,
        league_id: int,
        scoring_period: int,
        points: Mapping[int, float | None],
        at: float,
    ) -> int:
        """Keep one poll of a week, returning how many projections changed."""
        changed = []
        for player_id, value in points.items():
            key = (season, league_id, scoring_period, player_id)
            if key in self._latest:
                if self._latest[key] == value:
                    continue
            elif value is None:
                # Never projected is not a withdrawal.
                continue
            changed.append((player_id, value))
        self._connection.execute("BEGIN")
        try:
            self._connection.executemany(
                "INSERT INTO projections"
                " (seen_at, season, league_id, scoring_period, player_id, points)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (at, season, league_id, scoring_period, player_id, value)
                    for player_id, value in changed
                ],
            )
            self._connection.execute(
                "INSERT INTO polls"
                " (polled_at, season, league_id, scoring_period, players)"
                " VALUES (?, ?, ?, ?, ?)",
                (at, season, league_id, scoring_period, len(points)),
            )
            self._connection.execute("COMMIT")
        except BaseException:
            self._connection.execute("ROLLBACK")
            raise
        for player_id, value in changed:
            self._latest[(season, league_id, scoring_period, player_id)] = value
        return len(changed)

    def close(self) -> None:
        self._connection.close()


def open_projection_log(path: Path) -> ProjectionLog:
    return ProjectionLog(open_database(path, MIGRATIONS))


async def poll(http: EspnHttpClient, log: ProjectionLog) -> None:
    installation = read_installation()
    season, league_id = installation.season, installation.league_id
    league = await read_league(http, season=season, league_id=league_id, max_age=FRESH)
    first = league.current_scoring_period
    for week in range(first, min(first + WEEKS, LAST_PROJECTED_WEEK + 1)):
        # The smallest window ESPN accepts: it refuses a request for none.
        read = await read_players(
            http,
            season=season,
            league_id=league_id,
            scoring_period=week,
            limit=None,
            recent_results=1,
            max_age=FRESH,
        )
        points = {}
        for player in read.players:
            line = player.pregame_projection(season=season, scoring_period=week)
            points[player.player_id] = None if line is None else line.points
        changed = log.record(
            season=season,
            league_id=league_id,
            scoring_period=week,
            points=points,
            at=time(),
        )
        _logger.info(
            "projections read",
            extra={"scoring_period": week, "players": len(points), "changed": changed},
        )


async def serve(
    *,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    # No shared cache: every read here is fresh, and the observation record
    # beneath that cache would keep each multi-megabyte pool it saw.
    http = EspnHttpClient(credentials=read_credentials)
    log: ProjectionLog | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because systemd stops
                # restarting a unit that keeps failing at start.
                if log is None:
                    log = open_projection_log(projection_log_path())
                await poll(http, log)
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (
                EspnTransportError,
                OSError,
                UnknownSchema,
                sqlite3.Error,
            ) as failure:
                _logger.warning("poll failed", extra={"detail": str(failure)})
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        await http.aclose()
        if log is not None:
            log.close()


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
