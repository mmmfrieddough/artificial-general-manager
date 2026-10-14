"""The current fantasy reference: the league as one outer turn finds it.

Assembled and rendered when a turn is being prepared, from the canonical state
the source integrations already share.
"""

import asyncio
import logging
import sqlite3
from datetime import UTC, datetime

from espn_fantasy.transport import EspnHttpClient
from fantasy_data import CACHE_SOURCE, PageClient, open_client, open_site_client
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteProjectionObservations,
    UnknownSchema,
    open_espn_cache,
    open_projections,
    open_read_cache,
    read_credentials,
    read_installation,
    state_path,
)
from fantasy_telemetry import configure, log_file

from .assembly import DatasetState, Inactives, Snapshot, SourceNote, assemble
from .render import CLOSING, OPENING, render
from .tape import Tape

SERVICE = "fantasy-reference"

_logger = logging.getLogger(__name__)

__all__ = [
    "CLOSING",
    "OPENING",
    "SERVICE",
    "DatasetState",
    "Inactives",
    "Snapshot",
    "SourceNote",
    "Tape",
    "assemble",
    "build",
    "main",
    "render",
]


def _projections() -> SqliteProjectionObservations | None:
    """None where the record cannot be opened: the reference then renders
    ESPN's figures with no times beside them."""
    try:
        return open_projections()
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning(
            "projection observations unavailable", extra={"detail": str(failure)}
        )
        return None


def _football() -> tuple[PageClient, PageClient]:
    """The same shared cache the data MCP reads these providers through, so one
    retrieval serves the turn and the tool both."""
    cache = open_read_cache(state_path(), source=CACHE_SOURCE)
    return open_client(cache), open_site_client(cache)


async def _assemble(installation: Installation) -> Snapshot:
    # Composed the way every process in this installation composes it, or they
    # stop sharing documents and their combined traffic outgrows the policy the
    # transport is sized for.
    http = EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())
    projections = _projections()
    football, site = _football()
    try:
        return await assemble(http, installation, projections, football, site)
    finally:
        await http.aclose()
        await football.aclose()
        await site.aclose()
        if projections is not None:
            projections.close()


async def build() -> str:
    """The reference for the bound installation, in whatever state it is in.

    An installation with no league, no credentials, or a state file this build
    cannot open still renders what it does know: raising here would leave the
    turn with nothing at all, and what it is missing is itself orientation.
    """
    installation = None
    try:
        installation = read_installation()
        # Asked for here rather than left to the first request, so an
        # installation holding a league and no cookies still renders the league.
        read_credentials()
        return render(await _assemble(installation))
    except NotConfigured as absent:
        note = SourceNote("ESPN installation", DatasetState.UNAVAILABLE, absent.detail)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        note = SourceNote("installation state", DatasetState.UNAVAILABLE, str(failure))
    return render(
        Snapshot(run_at=datetime.now(UTC), installation=installation, notes=(note,))
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    print(asyncio.run(build()), end="")
