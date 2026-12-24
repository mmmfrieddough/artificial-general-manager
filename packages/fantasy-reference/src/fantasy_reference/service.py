"""The Fantasy Reference service.

It keeps the current reference ready in a file, rendered again as what it is
built from changes.
"""

import logging
import sqlite3
import time
from contextlib import closing, suppress
from pathlib import Path
from threading import Thread

from espn_fantasy import replace_text
from fantasy_state import (
    LIVE,
    NotConfigured,
    UnknownSchema,
    credentials_path,
    open_history,
    profile_path,
    read_credentials,
    read_installation,
    reference_path,
    runner,
    season_runner,
)
from fantasy_telemetry import configure, log_file

from . import SERVICE, build
from .assembly import prepare
from .live_week import LiveWeek

CHECK_INTERVAL = 1.0
"""Seconds between looks at the history, and how long it has to hold still to
count as settled."""

IDLE_INTERVAL = 0.1
"""Seconds between looks at an empty queue. During games this adds to the age of
every answer."""

_logger = logging.getLogger(__name__)


class Renderer:
    def __init__(self) -> None:
        self._seen: tuple[int | None, ...] | None = None
        self._rendered: tuple[int | None, ...] | None = None

    def check(self) -> None:
        """Every poll advances time-sensitive content even if no facts change.
        Season estimates can update every slice, so only the poll must settle."""
        state = _state()
        # A poll keeps a dozen reads one after the other, and each would
        # otherwise be a render of its own.
        settled, self._seen = state == self._seen, state
        found = state + season_runner.revision()
        if not settled or found == self._rendered:
            return
        # Whether or not the render works: one that fails waits for the next
        # change instead of failing again at every look.
        self._rendered = found
        try:
            replace_text(reference_path(), build())
        except Exception:
            _logger.exception("reference not rendered")
            # The one there is from before the change, and none is better than
            # one no longer true.
            reference_path().unlink(missing_ok=True)


def _state() -> tuple[int | None, ...]:
    """What tells one state of the installation from another: the history's
    latest attempt but the live games', which nothing here shows and which come
    every few seconds, and when the league and the login were last installed."""
    try:
        with closing(open_history(readonly=True)) as history:
            latest = history.latest_attempt(but=LIVE)
    except (OSError, UnknownSchema, sqlite3.Error):
        latest = None
    return (
        None if latest is None else latest.attempt_id,
        _written(profile_path()),
        _written(credentials_path()),
    )


def _written(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def _prepare() -> None:
    installation = read_installation()
    read_credentials()
    with closing(open_history(readonly=True)) as history:
        prepare(installation, history)


def _work() -> None:
    prepared = None
    state: tuple[int | None, ...] = (None,)
    look = 0.0
    week = LiveWeek()
    kinds = (season_runner.SEASON, week.kind)
    while True:
        if time.monotonic() >= look:
            look = time.monotonic() + CHECK_INTERVAL
            state = _state()
            if state != prepared:
                try:
                    if all(part is not None for part in state):
                        with suppress(NotConfigured):
                            _prepare()
                    prepared = state
                except Exception:
                    _logger.exception("season not prepared")
        try:
            if all(part is not None for part in state):
                with suppress(NotConfigured):
                    week.look()
        except Exception:
            _logger.exception("live week not queued")
            time.sleep(CHECK_INTERVAL)
        try:
            if not runner.work(kinds):
                time.sleep(IDLE_INTERVAL)
        except Exception:
            _logger.exception("queued work interrupted")
            time.sleep(CHECK_INTERVAL)


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    Thread(target=_work, daemon=True).start()
    renderer = Renderer()
    while True:
        renderer.check()
        time.sleep(CHECK_INTERVAL)
