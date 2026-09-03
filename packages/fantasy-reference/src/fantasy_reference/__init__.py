"""The current fantasy reference: the league as one outer turn finds it.

Assembled and rendered when a turn is being prepared, from the canonical state
the source integrations already share. It reaches no MCP, and it keeps no
rendered file up to date between turns.
"""

import asyncio
from datetime import UTC, datetime

from espn_fantasy.transport import EspnHttpClient
from fantasy_state import (
    NotConfigured,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .assembly import (
    LEAGUE_RULES,
    LIVE,
    SEASON_STRUCTURE,
    DatasetState,
    Snapshot,
    SourceNote,
    assemble,
)
from .render import CLOSING, OPENING, render

SERVICE = "fantasy-reference"

__all__ = [
    "CLOSING",
    "LEAGUE_RULES",
    "LIVE",
    "OPENING",
    "SEASON_STRUCTURE",
    "SERVICE",
    "DatasetState",
    "Snapshot",
    "SourceNote",
    "assemble",
    "build",
    "main",
    "open_connection",
    "render",
]


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


async def build() -> str:
    """The reference for the bound installation, in whatever state it is in.

    An installation with no league or no credentials still renders: that it has
    none is the orientation a turn needs, and raising here would leave the turn
    with nothing at all.
    """
    try:
        installation = read_installation()
        read_credentials()
    except NotConfigured as absent:
        return render(
            Snapshot(
                run_at=datetime.now(UTC),
                installation=None,
                notes=(
                    SourceNote("ESPN league", DatasetState.UNAVAILABLE, absent.detail),
                ),
            )
        )
    http = open_connection()
    try:
        return render(await assemble(http, installation))
    finally:
        await http.aclose()


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    print(asyncio.run(build()), end="")
