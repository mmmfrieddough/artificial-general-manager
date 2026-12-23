"""The Fantasy Reference service.

It keeps the current reference in a file, rendered again whenever the history
changes, so a turn reads one that is ready rather than waiting for a render.
"""

import logging
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from espn_fantasy import replace_text
from fantasy_state import (
    UnknownSchema,
    credentials_path,
    open_history,
    profile_path,
    reference_path,
)
from fantasy_telemetry import configure, log_file

from . import SERVICE, build

CHECK_INTERVAL = 1.0
"""Seconds between looks at the history, each one short query."""

RENDER_INTERVAL = 300.0
"""Seconds before a reference is rendered again with nothing changed, since
what has started, passed, or gone unread depends on the time. The context
plugin takes a file twice this old as left by a service that has stopped."""

_logger = logging.getLogger(__name__)


class Renderer:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._seen: tuple[int | None, ...] | None = None
        self._rendered: tuple[int | None, ...] | None = None
        self._rendered_at = -math.inf

    def check(self, now: float) -> None:
        """Render again if anything the reference is built from has changed and
        settled, or the last render is old. `now` is in seconds on a clock that
        only moves forward."""
        found = _state()
        # A poll keeps the league and its matchups one after the other, and
        # odds played out between the two would mix one week with another.
        settled, self._seen = found == self._seen, found
        if not settled:
            return
        if found == self._rendered and now - self._rendered_at < RENDER_INTERVAL:
            return
        # Before the render, so a change that lands during it is seen as one.
        self._rendered, self._rendered_at = found, now
        try:
            replace_text(self._path, build())
        except Exception:
            _logger.exception("reference not rendered")
            # The one before the change is no longer true, and without it a turn
            # renders its own or says it could not.
            self._path.unlink(missing_ok=True)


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


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    renderer = Renderer(reference_path())
    while True:
        renderer.check(time.monotonic())
        time.sleep(CHECK_INTERVAL)
