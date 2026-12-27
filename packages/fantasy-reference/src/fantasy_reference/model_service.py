"""The Fantasy Model service.

It keeps the season odds and the live week's odds up to date, playing the
queue's jobs. Python runs one thread of a process at a time, so whatever else ran
in this one would hold the simulations up.
"""

import logging
import time
from contextlib import closing, suppress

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
    seen = prepared = None
    look = 0.0
    week = LiveWeek()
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
            if runner.work(kinds):
                week.record()
            else:
                time.sleep(IDLE_INTERVAL)
        except Exception:
            _logger.exception("queued work interrupted")
            time.sleep(CHECK_INTERVAL)
