"""The state a rebuild may not throw away, and the one file holding it.

Apart from the read cache because that is regenerable from ESPN and these rows
are not. One migration list because one file carries one schema version, so a
table added here is a version every reader of the file migrates through.
"""

import sqlite3
from pathlib import Path

from .store import open_database

MIGRATIONS = (
    (
        """
        CREATE TABLE observations (
            source      TEXT NOT NULL,
            dataset     TEXT NOT NULL,
            request     TEXT NOT NULL,
            observed_at REAL NOT NULL,
            digest      TEXT NOT NULL,
            body        BLOB NOT NULL
        )
        """,
        """
        CREATE INDEX observations_subject
            ON observations (source, dataset, request, observed_at)
        """,
    ),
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


def open_durable(path: Path) -> sqlite3.Connection:
    return open_database(path, MIGRATIONS)
