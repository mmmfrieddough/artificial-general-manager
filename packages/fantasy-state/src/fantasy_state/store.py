"""The SQLite files this installation keeps, and how one is opened.

Each file carries its own migration list and its own `user_version`, so files
with different lifetimes migrate independently.
"""

import sqlite3
from collections.abc import Sequence
from pathlib import Path
from time import sleep

type Migrations = Sequence[Sequence[str]]
"""One entry per schema version, each the statements that reach it from the
version before."""

# Long enough to outlast another process writing a document, short enough that
# a caller holding a lock it will not release is reported rather than waited on.
_BUSY_TIMEOUT_MS = 5000

# Enough of them to outlast the schema creation another process is making, which
# is the only thing that holds the file long enough to matter here.
_WAL_ATTEMPTS = 10
_WAL_RETRY = 0.05


class UnknownSchema(Exception):
    """The file was written by a version this one does not know how to read."""


def open_database(
    path: Path, migrations: Migrations, *, readonly: bool = False
) -> sqlite3.Connection:
    """Open one state file, creating it and migrating it where behind.

    Read-only opens the file as it is: nothing is created, switched, or
    migrated, and a file that is not there is an error rather than a new one.
    """
    if readonly:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
        return connection
    path.parent.mkdir(parents=True, exist_ok=True)
    # Autocommit: a document one process stores is of no use to the next until
    # its transaction ends, and every statement here is complete on its own.
    connection = sqlite3.connect(path, isolation_level=None)
    # Before the first statement that takes a lock, or a second process opening
    # the same file reports it busy rather than waiting for it.
    connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    _enable_wal(connection)
    connection.execute("PRAGMA synchronous = NORMAL")
    _migrate(connection, migrations)
    return connection


def _enable_wal(connection: sqlite3.Connection) -> None:
    """Put the file in WAL, which is a property of the file rather than of this
    connection, so whoever finds it unset sets it.

    SQLite refuses the change outright while another connection holds the file
    and does not consult `busy_timeout` for this one, and several processes
    opening a new file at once is exactly that.
    """
    for attempt in range(_WAL_ATTEMPTS):
        if connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal":
            return
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError:
            if attempt == _WAL_ATTEMPTS - 1:
                raise
            sleep(_WAL_RETRY)


def _migrate(connection: sqlite3.Connection, migrations: Migrations) -> None:
    """Apply what this file is behind on, under the write lock, so that two
    processes opening a new file at the same moment leave one of them creating
    it and the other finding it there. Once it is current, opening the file
    takes no lock at all."""
    current = len(migrations)
    if connection.execute("PRAGMA user_version").fetchone()[0] == current:
        return
    connection.execute("BEGIN IMMEDIATE")
    with connection:
        applied = connection.execute("PRAGMA user_version").fetchone()[0]
        if applied > current:
            raise UnknownSchema(f"state schema version {applied}")
        for version in migrations[applied:]:
            for statement in version:
                connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {current}")
