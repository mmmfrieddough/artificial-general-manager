"""The read cache the source integrations share, and the claim that keeps two
of them from refreshing the same request at once.

A file rather than a dictionary because the callers are separate processes: an
MCP child started for one turn reuses what the child before it retrieved, and
a refresh already under way elsewhere holds the others off instead of being
repeated.
"""

import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path
from time import sleep, time

from espn_fantasy.transport import CachedRead, CacheKey

CACHE_LIFETIME = 86400.0
"""Seconds a document is kept at all. Past a day nothing has asked for it, and
what it holds is too old to be worth revalidating."""

REFRESH_LEASE = 30.0
"""Seconds a claim survives unreleased. Longer than the read it covers, so a
caller still waiting on ESPN keeps its claim, and short enough that a process
killed mid-request delays the next caller once rather than until it returns."""

_SCHEMA_VERSION = 1

_SCHEMA = (
    """
    CREATE TABLE cached_reads (
        source       TEXT NOT NULL,
        dataset      TEXT NOT NULL,
        request      TEXT NOT NULL,
        document     TEXT NOT NULL,
        etag         TEXT,
        retrieved_at REAL NOT NULL,
        PRIMARY KEY (source, dataset, request)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE refresh_leases (
        source     TEXT NOT NULL,
        dataset    TEXT NOT NULL,
        request    TEXT NOT NULL,
        holder     TEXT NOT NULL,
        expires_at REAL NOT NULL,
        PRIMARY KEY (source, dataset, request)
    ) WITHOUT ROWID
    """,
)

# Long enough to outlast another process writing a document, short enough that
# a caller holding a lock it will not release is reported rather than waited on.
_BUSY_TIMEOUT_MS = 5000

# Enough of them to outlast the schema creation another process is making, which
# is the only thing that holds the file long enough to matter here.
_WAL_ATTEMPTS = 10
_WAL_RETRY = 0.05


class UnknownSchema(Exception):
    """The file was written by a version this one does not know how to read."""


class SqliteReadCache:
    """Cached source documents keyed by the exact request that retrieved them."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        source: str,
        lifetime: float = CACHE_LIFETIME,
        lease: float = REFRESH_LEASE,
        now: Callable[[], float] = time,
    ) -> None:
        self._connection = connection
        self._source = source
        self._lifetime = lifetime
        self._lease = lease
        self._now = now

    def load(self, key: CacheKey) -> CachedRead | None:
        row = self._connection.execute(
            "SELECT document, etag, retrieved_at FROM cached_reads"
            " WHERE source = ? AND dataset = ? AND request = ?",
            (self._source, key.dataset, key.request),
        ).fetchone()
        if row is None:
            return None
        document, etag, retrieved_at = row
        age = self._now() - retrieved_at
        if not 0.0 <= age <= self._lifetime:
            # A document stamped in the future means the clock stepped back,
            # and nothing here knows how far, so its age is unusable.
            return None
        return CachedRead(document=document, etag=etag, age=age)

    def store(self, key: CacheKey, *, document: str, etag: str | None) -> None:
        now = self._now()
        self._connection.execute(
            "INSERT INTO cached_reads"
            " (source, dataset, request, document, etag, retrieved_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (source, dataset, request) DO UPDATE SET"
            " document = excluded.document, etag = excluded.etag,"
            " retrieved_at = excluded.retrieved_at",
            (self._source, key.dataset, key.request, document, etag, now),
        )
        self._connection.execute(
            "DELETE FROM cached_reads WHERE source = ? AND retrieved_at < ?",
            (self._source, now - self._lifetime),
        )

    def renew(self, key: CacheKey) -> None:
        self._connection.execute(
            "UPDATE cached_reads SET retrieved_at = ?"
            " WHERE source = ? AND dataset = ? AND request = ?",
            (self._now(), self._source, key.dataset, key.request),
        )

    def invalidate(self, dataset: str) -> None:
        self._connection.execute(
            "DELETE FROM cached_reads WHERE source = ? AND dataset = ?",
            (self._source, dataset),
        )

    def claim_refresh(self, key: CacheKey) -> str | None:
        holder = uuid.uuid4().hex
        now = self._now()
        cursor = self._connection.execute(
            "INSERT INTO refresh_leases (source, dataset, request, holder, expires_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (source, dataset, request) DO UPDATE SET"
            " holder = excluded.holder, expires_at = excluded.expires_at"
            " WHERE expires_at <= ?",
            (self._source, key.dataset, key.request, holder, now + self._lease, now),
        )
        return holder if cursor.rowcount == 1 else None

    def release_refresh(self, key: CacheKey, holder: str) -> None:
        # The holder is checked because an expired claim is another caller's by
        # then, and releasing it would let a third start a duplicate refresh.
        self._connection.execute(
            "DELETE FROM refresh_leases"
            " WHERE source = ? AND dataset = ? AND request = ? AND holder = ?",
            (self._source, key.dataset, key.request, holder),
        )

    def close(self) -> None:
        self._connection.close()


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


def _migrate(connection: sqlite3.Connection) -> None:
    """Create the schema, under the write lock, so that two processes opening a
    new file at the same moment leave one of them creating it and the other
    finding it there. Once it exists, opening the file takes no lock at all."""
    if connection.execute("PRAGMA user_version").fetchone()[0] == _SCHEMA_VERSION:
        return
    connection.execute("BEGIN IMMEDIATE")
    with connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        elif version != _SCHEMA_VERSION:
            raise UnknownSchema(f"state schema version {version}")


def connect(path: Path) -> sqlite3.Connection:
    """Open the shared state file, creating it and its schema where absent."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Autocommit: a document one process stores is of no use to the next until
    # its transaction ends, and every statement here is complete on its own.
    connection = sqlite3.connect(path, isolation_level=None)
    # Before the first statement that takes a lock, or a second process opening
    # the same file reports it busy rather than waiting for it.
    connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    _enable_wal(connection)
    connection.execute("PRAGMA synchronous = NORMAL")
    _migrate(connection)
    return connection


def open_read_cache(path: Path, *, source: str) -> SqliteReadCache:
    return SqliteReadCache(connect(path), source=source)
