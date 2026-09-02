"""The Fantasy Events service.

It only observes: every poll records what ESPN says about waiver processing and
what it projects, and nothing reads the rows back yet. A run before the league
is connected waits rather than failing.
"""

import asyncio
import logging
import sqlite3
import time

from espn_fantasy import read_league
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    NotConfigured,
    SqliteObservations,
    observations_path,
    open_connection,
    open_observations,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .recording import FRESH, record_projections, record_waiver_state

SERVICE = "fantasy-events"

WAIVER_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a processing run to the millisecond, so a
poll has to catch the transition rather than be timed to it."""

PROJECTION_INTERVAL = 21600.0
"""Seconds between projection reads. A stored projection moves over days, and
this is several reads per week either side of a week being played."""

_logger = logging.getLogger(__name__)


async def serve(*, once: bool = False) -> None:
    """Poll until the process is stopped, or once where a caller is checking."""
    observations = open_observations(observations_path())
    http = open_connection()
    projections_due = 0.0
    try:
        while True:
            now = time.monotonic()
            projections = now >= projections_due
            try:
                await _poll(http, observations, projections=projections)
                if projections:
                    projections_due = now + PROJECTION_INTERVAL
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (EspnTransportError, OSError, sqlite3.Error) as failure:
                # A poll lost to one of these costs a poll; the process
                # exiting costs the season, because systemd stops restarting a
                # unit that keeps failing and nothing says so.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            if once:
                return
            await asyncio.sleep(WAIVER_INTERVAL)
    finally:
        await http.aclose()
        observations.close()


async def _poll(
    http: EspnHttpClient,
    observations: SqliteObservations,
    *,
    projections: bool,
) -> None:
    installation = read_installation()
    league = await read_league(
        http,
        season=installation.season,
        league_id=installation.league_id,
        max_age=FRESH,
    )
    recorded = await record_waiver_state(http, observations, league)
    if projections:
        recorded += await record_projections(http, observations, league)
    _logger.info("polled", extra={"recorded": recorded})


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
