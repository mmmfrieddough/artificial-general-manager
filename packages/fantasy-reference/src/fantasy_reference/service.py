"""The Fantasy Reference service.

It keeps the current reference ready in a file, rendered again as what it is
built from changes.
"""

import logging
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Thread

from espn_fantasy import replace_text
from fantasy_state import (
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

CHECK_INTERVAL = 1.0
"""Seconds between looks at the history, and how long it has to hold still to
count as settled."""

IDLE_INTERVAL = 0.1
"""Seconds between looks at an empty queue. During games a new state is what
usually ends the wait, and every second of it shows as an older answer."""

KINDS: tuple[runner.Kind, ...] = (season_runner.SEASON,)
"""What this service plays out. It is the one process that takes every kind, so
what a kind keeps between slices is kept here."""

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
    latest attempt, and when the league and the login were last installed."""
    try:
        with closing(open_history(readonly=True)) as history:
            latest = history.latest_attempt()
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


def _work() -> None:
    prepared = None
    while True:
        state = _state()
        if state != prepared:
            # Whether or not it works: inputs that cannot be prepared wait for
            # the next change instead of holding up everything else queued.
            prepared = state
            try:
                if all(part is not None for part in state):
                    installation = read_installation()
                    read_credentials()
                    with closing(open_history(readonly=True)) as history:
                        prepare(installation, history)
            except NotConfigured:
                pass
            except Exception:
                _logger.exception("season not prepared")
        try:
            if not runner.work(KINDS):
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
