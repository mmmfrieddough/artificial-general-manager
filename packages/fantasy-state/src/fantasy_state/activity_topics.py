"""The league activity feed's topics already read, so a turn asks ESPN only for
what was posted since."""

import json
import sqlite3
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from espn_fantasy import HeldFeed

from .read_cache import connect


class SqliteActivityTopics:
    """One team's reading of the feed, kept for the season: a topic does not
    change once posted, and a season's feed is a few hundred of them."""

    def __init__(self, connection: sqlite3.Connection, *, team_id: int) -> None:
        self._connection = connection
        self._team_id = team_id

    def held(self, *, season: int, league_id: int) -> HeldFeed:
        documents = self._connection.execute(
            "SELECT document FROM activity_topics"
            " WHERE season = ? AND league_id = ? AND team_id = ?",
            (season, league_id, self._team_id),
        )
        covered = self._connection.execute(
            "SELECT covered_from FROM activity_coverage"
            " WHERE season = ? AND league_id = ? AND team_id = ?",
            (season, league_id, self._team_id),
        ).fetchone()
        topics = (json.loads(document) for (document,) in documents)
        return HeldFeed(
            topics={topic["id"]: topic for topic in topics},
            covered_from=(
                None if covered is None else datetime.fromtimestamp(covered[0], UTC)
            ),
        )

    def hold(
        self,
        *,
        season: int,
        league_id: int,
        topics: Iterable[Mapping[str, Any]],
        covered_from: datetime,
    ) -> None:
        """One transaction, so a coverage is never recorded without the topics
        that make it true."""
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT OR REPLACE INTO activity_topics"
                " (season, league_id, team_id, topic_id, document)"
                " VALUES (?, ?, ?, ?, ?)",
                [
                    (season, league_id, self._team_id, topic["id"], json.dumps(topic))
                    for topic in topics
                ],
            )
            self._connection.execute(
                "INSERT OR REPLACE INTO activity_coverage"
                " (season, league_id, team_id, covered_from) VALUES (?, ?, ?, ?)",
                (season, league_id, self._team_id, covered_from.timestamp()),
            )

    def close(self) -> None:
        self._connection.close()


def open_activity_topic_store(path: Path, *, team_id: int) -> SqliteActivityTopics:
    return SqliteActivityTopics(connect(path), team_id=team_id)
