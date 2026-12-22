"""The state a rebuild may not throw away, and the one file holding it.

One migration list because one file carries one schema version, so a table
added here is a version every reader of the file migrates through.
"""

import sqlite3
from pathlib import Path

from .store import open_database

MIGRATIONS = (
    # An empty entry is a retired table's, and still counted: a file's schema
    # version is how many entries it has applied, so removing one would read
    # every file written since as newer.
    (),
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
    (),
    (
        """
        CREATE TABLE projection_snapshots (
            season   INTEGER NOT NULL,
            game_id  INTEGER NOT NULL,
            ended_at REAL NOT NULL,
            taken_at REAL NOT NULL,
            players  TEXT NOT NULL,
            PRIMARY KEY (season, game_id)
        ) WITHOUT ROWID
        """,
    ),
    ("DROP TABLE projection_snapshots",),
    (
        """
        CREATE TABLE event_cursors (
            season      INTEGER NOT NULL,
            league_id   INTEGER NOT NULL,
            attempt_id  INTEGER NOT NULL,
            finished_at REAL NOT NULL,
            PRIMARY KEY (season, league_id)
        ) WITHOUT ROWID
        """,
    ),
    ("DROP TABLE projection_observations",),
)


def open_durable(path: Path) -> sqlite3.Connection:
    return open_database(path, MIGRATIONS)
