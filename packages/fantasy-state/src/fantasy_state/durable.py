"""The state a rebuild may not throw away, and the one file holding it.

One migration list because one file carries one schema version, so a table
added here is a version every reader of the file migrates through.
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
    (
        # Both key on a source name this schema does not enumerate, so a source
        # the service starts reading needs no migration of its own.
        """
        CREATE TABLE event_sources (
            source         TEXT NOT NULL,
            established_at REAL NOT NULL,
            PRIMARY KEY (source)
        ) WITHOUT ROWID
        """,
        """
        CREATE TABLE event_checkpoints (
            source      TEXT NOT NULL,
            subject     TEXT NOT NULL,
            recorded_at REAL NOT NULL,
            PRIMARY KEY (source, subject)
        ) WITHOUT ROWID
        """,
    ),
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
    ("DROP TABLE observations",),
)


def open_durable(path: Path) -> sqlite3.Connection:
    return open_database(path, MIGRATIONS)
