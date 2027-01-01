"""The Fantasy Model service.

It keeps the season odds and the live week's odds up to date, and answers what
lineups make of the week's games, playing the queue's jobs on a single pool of
workers.
"""

import logging
import os
import signal
import sqlite3
import time
from collections.abc import Mapping
from concurrent.futures import BrokenExecutor
from contextlib import closing, suppress
from typing import Any

from fantasy_data.live_starts import played_at
from fantasy_data.play_words import describe
from fantasy_engine.workers import Workers, pool
from fantasy_state import (
    STOPPAGES,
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
from .lineup_odds import lineup_kind
from .live_week import LiveWeek
from .service import CHECK_INTERVAL, recorded_state

SERVICE = "fantasy-model"

IDLE_INTERVAL = 0.1
"""Seconds between looks at an empty queue. During games this adds to the age of
every answer."""

PLAY = ("played_at", "said", "who", "plays", "effects", "found", "changes")
"""What is kept of a play."""

_logger = logging.getLogger(__name__)


def _prepare() -> None:
    installation = read_installation()
    read_credentials()
    with closing(open_history(readonly=True)) as history:
        prepare(installation, history)


def _plays(
    season: int, answer: week_runner.Answer
) -> list[tuple[int, int, dict[str, Any]]]:
    """Each game's last play in an answer, and any first counted together with it,
    whose effect that one has."""
    found = answer.result
    # An answer from before plays were kept says too little of them.
    last = [one for one in (*found["games"], *found.get("rest", ())) if "said" in one]
    plays = [
        (one["id"], one["play"], {name: one[name] for name in PLAY}) for one in last
    ]
    if several := [one for one in last if one["plays"] > 1]:
        with closing(open_history(readonly=True)) as history:
            at = history.latest_attempt()
            assert at is not None
            for one in several:
                known = history.live_game_at(
                    season=season, game_id=one["id"], at=at.attempt_id
                ).plays
                earlier = [
                    play_id
                    for play_id, play in sorted(known.items())
                    if play_id < one["play"] and play["type"]["id"] not in STOPPAGES
                ]
                plays += [
                    (one["id"], play_id, _alone(known[play_id]))
                    for play_id in earlier[1 - one["plays"] :]
                ]
    return plays


def _before(answer: week_runner.Answer) -> dict[int, float]:
    """What each starter whose game has yet to kick off is expected to score."""
    found = answer.result
    waiting = {one["id"] for one in found.get("rest", ()) if not one["over"]}
    return {
        one["id"]: one["expected"]
        for lineup in found.get("lineups", {}).values()
        for one in lineup
        if one["game"] in waiting
    }


def _alone(play: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "played_at": played_at(play),
        "said": describe(play),
        "who": sorted({one["athlete"] for one in play.get("participants", ())}),
        "plays": 1,
        "effects": {},
        "found": {},
        "changes": {},
    }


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
            runs.record_plays(
                season=season,
                league_id=league_id,
                period=period,
                at=answer.state_at,
                plays=_plays(season, answer),
            )
            runs.record_players(
                season=season,
                league_id=league_id,
                period=period,
                expected=_before(answer),
            )
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("live odds not kept", extra={"detail": str(failure)})
    # Even where it could not be kept, or every slice would try again.
    return answer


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
    kept: week_runner.Answer | None = None
    kinds = (season_runner.SEASON, week.kind, lineup_kind(week))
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
            if runner.work(kinds, workers):
                kept = keep_odds(week, kept)
            else:
                time.sleep(IDLE_INTERVAL)
        except BrokenExecutor:
            # The supervisor restarts the service with a fresh pool.
            raise
        except Exception:
            _logger.exception("queued work interrupted")
            time.sleep(CHECK_INTERVAL)
