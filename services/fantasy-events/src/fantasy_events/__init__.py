"""The Fantasy Events service.

It polls the league, notices what changed, and hands an event to whatever will
carry it to the agent. Every read it makes is recorded underneath it by the
shared cache, so the record of what ESPN said accumulates without this service
knowing about it.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Callable

from espn_fantasy import (
    read_league,
    read_pending_transactions,
    read_teams,
    read_transactions,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import NotConfigured, open_connection, read_installation
from fantasy_telemetry import configure, log_file

from .events import Deliver, executed_transactions, record_only

SERVICE = "fantasy-events"

POLL_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a waiver run to the millisecond, so this
has to catch a transition rather than be timed to one."""

FRESH = 0.0
"""What every read here asks for, since a poll exists to find out whether
anything moved since the last one."""

_logger = logging.getLogger(__name__)


async def serve(
    *,
    connect: Callable[[], EspnHttpClient] = open_connection,
    deliver: Deliver = record_only,
    once: bool = False,
) -> None:
    """Poll until the process is stopped, or once where a caller is checking."""
    http = connect()
    # A restart announces nothing rather than replaying the league's history:
    # the first poll takes what is already there as the starting point.
    seen: set[str] | None = None
    try:
        while True:
            try:
                seen = await _poll(http, deliver, seen)
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (EspnTransportError, OSError, sqlite3.Error) as failure:
                # A poll lost to one of these costs a poll; the process
                # exiting costs every poll after it, because systemd stops
                # restarting a unit that keeps failing and nothing says so.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            if once:
                return
            await asyncio.sleep(POLL_INTERVAL)
    finally:
        await http.aclose()


async def _poll(
    http: EspnHttpClient, deliver: Deliver, seen: set[str] | None
) -> set[str]:
    installation = read_installation()
    season, league_id = installation.season, installation.league_id
    await read_league(http, season=season, league_id=league_id, max_age=FRESH)
    await read_teams(http, season=season, league_id=league_id, max_age=FRESH)
    await read_pending_transactions(
        http, season=season, league_id=league_id, max_age=FRESH
    )
    history = await read_transactions(
        http, season=season, league_id=league_id, max_age=FRESH
    )

    if seen is None:
        return {record.transaction_id for record in history}
    for event in executed_transactions(history, seen):
        deliver(event)
    return seen


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
