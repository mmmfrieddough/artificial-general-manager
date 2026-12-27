"""The Fantasy Model service.

It keeps the season odds and the live week's odds up to date, playing the
queue's jobs on a single pool of workers.
"""

import logging
import os
import signal
import time
from concurrent.futures import BrokenExecutor
from contextlib import closing, suppress

from fantasy_engine.workers import Workers, pool
from fantasy_state import (
    NotConfigured,
    open_history,
    read_credentials,
    read_installation,
    runner,
    season_runner,
)
from fantasy_telemetry import configure, log_file

from .assembly import prepare
from .live_week import LiveWeek
from .service import CHECK_INTERVAL, recorded_state

SERVICE = "fantasy-model"

IDLE_INTERVAL = 0.1
"""Seconds between looks at an empty queue. During games this adds to the age of
every answer."""

_logger = logging.getLogger(__name__)


def _prepare() -> None:
    installation = read_installation()
    read_credentials()
    with closing(open_history(readonly=True)) as history:
        prepare(installation, history)


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # Let the gateway and recorder run first when the machine is busy.
    os.nice(5)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with suppress(KeyboardInterrupt), pool() as workers:
        _serve(workers)


def _serve(workers: Workers | None) -> None:
    seen = prepared = None
    look = 0.0
    week = LiveWeek(workers)
    kinds = (season_runner.SEASON, week.kind)
    while True:
        if time.monotonic() >= look:
            look = time.monotonic() + CHECK_INTERVAL
            before, seen = seen, recorded_state()
            ready = all(part is not None for part in seen)
            # Held still for a look, so that a poll's many reads are prepared for once.
            if seen == before and seen != prepared:
                try:
                    if ready:
                        with suppress(NotConfigured):
                            _prepare()
                    prepared = seen
                except Exception:
                    _logger.exception("season not prepared")
        try:
            if ready:
                with suppress(NotConfigured):
                    week.look()
        except Exception:
            _logger.exception("live week not queued")
            time.sleep(CHECK_INTERVAL)
        try:
            if not runner.work(kinds, workers):
                time.sleep(IDLE_INTERVAL)
        except BrokenExecutor:
            # The supervisor restarts the service with a fresh pool.
            raise
        except Exception:
            _logger.exception("queued work interrupted")
            time.sleep(CHECK_INTERVAL)
