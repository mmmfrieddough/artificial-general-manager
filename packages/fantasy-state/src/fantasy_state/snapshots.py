"""Each NFL game's players' projected roles for the coming weeks, read just
after its final whistle, before ESPN takes the game into them."""

import json
import logging
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .durable import open_durable

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SnapshotPlayer:
    team: int
    position: int
    weeks: Mapping[int, tuple[float, float, float]]
    """Projected targets, carries and points, by each coming week he has a
    projection for."""


@dataclass(frozen=True, slots=True)
class ProjectionSnapshot:
    game_id: int
    ended_at: float
    """When the game was first seen over, within a poll of its final whistle."""
    taken_at: float
    players: Mapping[int, SnapshotPlayer]


class SqliteProjectionSnapshots:
    """A game's first snapshot is its only one, since a later read may already
    hold the game. A file that cannot be written or read behaves as an empty
    one: no failure here reaches a caller."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def record(self, *, season: int, snapshot: ProjectionSnapshot) -> None:
        players = {
            str(player_id): {
                "team": player.team,
                "position": player.position,
                "weeks": {
                    str(week): list(usage) for week, usage in player.weeks.items()
                },
            }
            for player_id, player in snapshot.players.items()
        }
        try:
            self._connection.execute(
                "INSERT INTO projection_snapshots"
                " (season, game_id, ended_at, taken_at, players)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (
                    season,
                    snapshot.game_id,
                    snapshot.ended_at,
                    snapshot.taken_at,
                    json.dumps(players),
                ),
            )
        except sqlite3.Error as failure:
            _logger.warning("snapshot not kept", extra={"detail": str(failure)})

    def read(
        self, *, season: int, game_ids: Iterable[int]
    ) -> dict[int, ProjectionSnapshot]:
        wanted = list(game_ids)
        try:
            rows = self._connection.execute(
                "SELECT game_id, ended_at, taken_at, players FROM projection_snapshots"
                f" WHERE season = ? AND game_id IN ({','.join('?' * len(wanted))})",
                (season, *wanted),
            ).fetchall()
        except sqlite3.Error as failure:
            _logger.warning("snapshots unread", extra={"detail": str(failure)})
            return {}
        return {
            int(game_id): ProjectionSnapshot(
                game_id=int(game_id),
                ended_at=float(ended_at),
                taken_at=float(taken_at),
                players={
                    int(player_id): SnapshotPlayer(
                        team=kept["team"],
                        position=kept["position"],
                        weeks={
                            int(week): (usage[0], usage[1], usage[2])
                            for week, usage in kept["weeks"].items()
                        },
                    )
                    for player_id, kept in json.loads(players).items()
                },
            )
            for game_id, ended_at, taken_at, players in rows
        }

    def close(self) -> None:
        self._connection.close()


def open_projection_snapshots(path: Path) -> SqliteProjectionSnapshots:
    return SqliteProjectionSnapshots(open_durable(path))
