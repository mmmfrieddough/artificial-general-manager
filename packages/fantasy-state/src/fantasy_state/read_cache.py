"""The read cache the source integrations share, and the claim that keeps two
of them from refreshing the same request at once.

A file rather than a dictionary because the callers are separate processes: an
MCP child started for one turn reuses what the child before it retrieved, and
a refresh already under way elsewhere holds the others off instead of being
repeated.
"""

import hashlib
import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path
from time import time

from espn_fantasy.transport import CachedRead, CacheKey

from .store import open_database

CACHE_LIFETIME = 86400.0
"""Seconds a document is kept at all. Past a day nothing has asked for it, and
what it holds is too old to be worth revalidating."""

REFRESH_LEASE = 30.0
"""Seconds a claim survives unreleased. Longer than the read it covers, so a
caller still waiting on ESPN keeps its claim, and short enough that a process
killed mid-request delays the next caller once rather than until it returns."""

_MIGRATIONS = (
    (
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
    ),
    (
        # Beside the cached documents because, like them, it is only what ESPN
        # already sent, and a file lost with it costs one longer read. Kept per
        # reading team, because a trade offer reaches only its two teams.
        """
        CREATE TABLE activity_topics (
            season    INTEGER NOT NULL,
            league_id INTEGER NOT NULL,
            team_id   INTEGER NOT NULL,
            topic_id  TEXT NOT NULL,
            document  TEXT NOT NULL,
            PRIMARY KEY (season, league_id, team_id, topic_id)
        ) WITHOUT ROWID
        """,
        """
        CREATE TABLE activity_coverage (
            season       INTEGER NOT NULL,
            league_id    INTEGER NOT NULL,
            team_id      INTEGER NOT NULL,
            covered_from REAL NOT NULL,
            PRIMARY KEY (season, league_id, team_id)
        ) WITHOUT ROWID
        """,
    ),
)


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
            (self._source, key.dataset, _indexed(key.request)),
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
            (self._source, key.dataset, _indexed(key.request), document, etag, now),
        )
        self._connection.execute(
            "DELETE FROM cached_reads WHERE source = ? AND retrieved_at < ?",
            (self._source, now - self._lifetime),
        )

    def renew(self, key: CacheKey) -> None:
        self._connection.execute(
            "UPDATE cached_reads SET retrieved_at = ?"
            " WHERE source = ? AND dataset = ? AND request = ?",
            (self._now(), self._source, key.dataset, _indexed(key.request)),
        )

    def invalidate(self, dataset: str) -> None:
        self._connection.execute(
            "DELETE FROM cached_reads WHERE source = ? AND dataset = ?",
            (self._source, dataset),
        )

    def last_retrieved(self) -> dict[str, float]:
        """When each dataset was last read from the source and accepted, as a
        new document or as one the source confirmed still stands."""
        rows = self._connection.execute(
            "SELECT dataset, MAX(retrieved_at) FROM cached_reads"
            " WHERE source = ? GROUP BY dataset",
            (self._source,),
        ).fetchall()
        return {str(dataset): float(at) for dataset, at in rows}

    def claim_refresh(self, key: CacheKey) -> str | None:
        holder = uuid.uuid4().hex
        now = self._now()
        cursor = self._connection.execute(
            "INSERT INTO refresh_leases (source, dataset, request, holder, expires_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (source, dataset, request) DO UPDATE SET"
            " holder = excluded.holder, expires_at = excluded.expires_at"
            " WHERE expires_at <= ?",
            (
                self._source,
                key.dataset,
                _indexed(key.request),
                holder,
                now + self._lease,
                now,
            ),
        )
        return holder if cursor.rowcount == 1 else None

    def release_refresh(self, key: CacheKey, holder: str) -> None:
        # The holder is checked because an expired claim is another caller's by
        # then, and releasing it would let a third start a duplicate refresh.
        self._connection.execute(
            "DELETE FROM refresh_leases"
            " WHERE source = ? AND dataset = ? AND request = ? AND holder = ?",
            (self._source, key.dataset, _indexed(key.request), holder),
        )

    def close(self) -> None:
        self._connection.close()


def _indexed(request: str) -> str:
    """The request in full is an address and a filter and can reach a kilobyte,
    so the key column holds a digest of it."""
    return hashlib.sha256(request.encode()).hexdigest()


def connect(path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    """Open the shared read-cache file, creating it where absent."""
    return open_database(path, _MIGRATIONS, readonly=readonly)


def open_read_cache(
    path: Path,
    *,
    source: str,
    readonly: bool = False,
    lifetime: float = CACHE_LIFETIME,
) -> SqliteReadCache:
    return SqliteReadCache(
        connect(path, readonly=readonly), source=source, lifetime=lifetime
    )
