"""The Fantasy Model service.

It keeps the season odds and the live week's odds up to date, playing the
queue's jobs. Python runs one thread of a process at a time, so whatever else ran
in this one would hold the simulations up.
"""

import logging
import sqlite3
import time
from contextlib import closing, suppress

from fantasy_state import (
    NotConfigured,
    UnknownSchema,
    open_history,
    open_model_runs,
    read_credentials,
    read_installation,
    runner,
    season_runner,
    week_runner,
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


def keep_odds(
    week: LiveWeek, last: week_runner.Answer | None
) -> week_runner.Answer | None:
    """Keep the week's newest answer as what the model said then: the first about each
    state, and later ones once they rest on twice the runs of `last` or on all of
    them, since closer ones differ by less than their own error. Returns the answer
    to pass as `last` next."""
    if week.question is None:
        return last
    season, league_id, period = week.question
    answer = last
    try:
        found = week_runner.latest(season, league_id, period)
        if found is None or found.finished is None:
            return last
        answer = found.finished
        if last is not None and last.job == answer.job:
            enough = min(2 * last.runs, week_runner.WEEK_MOST_RUNS)
            if answer.runs <= last.runs or answer.runs < enough:
                return last
        with closing(open_model_runs()) as runs:
            runs.record_week(
                season=season,
                league_id=league_id,
                period=period,
                state_at=answer.state_at,
                computed_at=answer.computed,
                model=answer.model,
                runs=answer.runs,
                matchups=answer.result["matchups"],
            )
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("live odds not kept", extra={"detail": str(failure)})
    # Even where it could not be kept, or every slice would try again.
    return answer


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    seen = prepared = None
    look = 0.0
    week = LiveWeek()
    kept: week_runner.Answer | None = None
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
                kept = keep_odds(week, kept)
            else:
                time.sleep(IDLE_INTERVAL)
        except Exception:
            _logger.exception("queued work interrupted")
            time.sleep(CHECK_INTERVAL)
