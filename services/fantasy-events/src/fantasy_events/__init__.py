"""The Fantasy Events service.

It observes and delivers nothing. Every poll records what ESPN says about
waiver processing and what it projects, so that two questions nothing yet
answers have the season's evidence behind them when they are asked. A run
before the league is connected finds no installation and waits.
"""

import asyncio
import logging
import sqlite3
import time

from espn_fantasy import read_league
from espn_fantasy.transport import CACHE_SOURCE, EspnHttpClient, EspnTransportError
from fantasy_state import (
    NotConfigured,
    SqliteObservations,
    observations_path,
    open_observations,
    open_read_cache,
    read_credentials,
    read_installation,
    state_path,
)
from fantasy_telemetry import configure, log_file

from .recording import FRESH, record_projections, record_waiver_state

SERVICE = "fantasy-events"

WAIVER_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a processing run to the millisecond and
publishes a pending claim's scheduled moment ahead of time, so a poll has to
catch the transition rather than time it. Narrowing this to a raised cadence
across the nightly window belongs with the capability that acts on a run."""

PROJECTION_INTERVAL = 21600.0
"""Seconds between projection reads. A stored projection moves over days, and
this is several reads per week either side of a week being played."""

_logger = logging.getLogger(__name__)


async def serve(*, once: bool = False) -> None:
    """Poll until the process is stopped, or once where a caller is checking."""
    observations = open_observations(observations_path())
    http = EspnHttpClient(
        credentials=read_credentials,
        cache=open_read_cache(state_path(), source=CACHE_SOURCE),
    )
    projections_due = 0.0
    try:
        while True:
            try:
                projections_due = await _poll(http, observations, projections_due)
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (EspnTransportError, OSError, sqlite3.Error) as failure:
                # ESPN, the disk, and the file this writes to are the three
                # that fail on their own. A poll lost to one costs a poll; the
                # process exiting costs the season, because systemd stops
                # restarting a unit that keeps failing and nothing says so.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            if once:
                return
            await asyncio.sleep(WAIVER_INTERVAL)
    finally:
        await http.aclose()
        observations.close()


async def _poll(
    http: EspnHttpClient, observations: SqliteObservations, projections_due: float
) -> float:
    installation = read_installation()
    league = await read_league(
        http,
        season=installation.season,
        league_id=installation.league_id,
        max_age=FRESH,
    )
    recorded = await record_waiver_state(http, observations, league)
    now = time.monotonic()
    if now >= projections_due:
        recorded += await record_projections(http, observations, league)
        projections_due = now + PROJECTION_INTERVAL
    _logger.info("polled", extra={"recorded": recorded})
    return projections_due


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
