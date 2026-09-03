"""The current fantasy reference: the league as one outer turn finds it.

Assembled and rendered when a turn is being prepared, from the canonical state
the source integrations already share. It reaches no MCP, and it keeps no
rendered file up to date between turns.
"""

import asyncio
import sqlite3
from datetime import UTC, datetime

from espn_fantasy.transport import EspnHttpClient
from fantasy_state import (
    Installation,
    NotConfigured,
    UnknownSchema,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .assembly import DatasetState, Snapshot, SourceNote, assemble
from .render import CLOSING, OPENING, render

SERVICE = "fantasy-reference"

__all__ = [
    "CLOSING",
    "OPENING",
    "SERVICE",
    "DatasetState",
    "Snapshot",
    "SourceNote",
    "assemble",
    "build",
    "main",
    "render",
]


async def _assemble(installation: Installation) -> Snapshot:
    # Composed the way every process in this installation composes it, or they
    # stop sharing documents and their combined traffic outgrows the policy the
    # transport is sized for.
    http = EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())
    try:
        return await assemble(http, installation)
    finally:
        await http.aclose()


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
