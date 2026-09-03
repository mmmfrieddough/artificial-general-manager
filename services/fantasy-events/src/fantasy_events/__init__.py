"""The Fantasy Events service.

It polls the league, notices what changed, and hands an event to whatever will
carry it to the agent.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable

from espn_fantasy import (
    read_league,
    read_pending_transactions,
    read_teams,
    read_transactions,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    NotConfigured,
    UnknownSchema,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .events import Deliver, executed_transactions, record_only

SERVICE = "fantasy-events"

POLL_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a waiver run to the millisecond, so this
has to catch a transition rather than be timed to one."""

FRESH = 0.0

OBSERVED = (read_league, read_teams, read_pending_transactions)
"""Read every poll and consumed by nothing. Deleting them as dead calls fails
no test and silently stops the league's waiver state reaching the record kept
beneath the cache."""

_logger = logging.getLogger(__name__)


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


async def serve(
    *,
    connect: Callable[[], EspnHttpClient] = open_connection,
    deliver: Deliver = record_only,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    http: EspnHttpClient | None = None
    # A restart announces nothing rather than replaying the league's history:
    # the first poll takes what is already there as the starting point.
    seen: set[str] | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a state file this
                # build cannot open would otherwise take the process with it.
                if http is None:
                    http = connect()
                seen = await _poll(http, deliver, seen)
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (
                EspnTransportError,
                OSError,
                UnknownSchema,
                sqlite3.Error,
            ) as failure:
                # systemd stops restarting a unit that keeps failing, so a
                # poll lost to one of these must not take the process with it.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        if http is not None:
            await http.aclose()


async def _poll(
    http: EspnHttpClient, deliver: Deliver, seen: set[str] | None
) -> set[str]:
    installation = read_installation()
    where = {"season": installation.season, "league_id": installation.league_id}
    # First: a failure in one of the observed reads must not cost the detection.
    history = await read_transactions(http, **where, max_age=FRESH)
    if seen is None:
        seen = {record.transaction_id for record in history}
    else:
        for event in executed_transactions(history, seen):
            deliver(event)
            seen.add(event.subject)

    for read in OBSERVED:
        await read(http, **where, max_age=FRESH)
    return seen


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
