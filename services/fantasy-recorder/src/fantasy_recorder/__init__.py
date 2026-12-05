"""The projection recorder.

It polls ESPN's PPR league template, which needs no login, and keeps each change
to a player's projections and injury status in the installation's projection
history, with the league's opponent ratings where the installation can read
them.
"""

import asyncio
import contextlib
import json
import logging
import signal
import sqlite3
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from espn_fantasy import (
    LAST_PROJECTED_WEEK,
    ProjectionLine,
    read_positional_ratings,
    read_season_state,
    read_template_projections,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    NotConfigured,
    SqliteProjectionHistory,
    UnknownSchema,
    bound_league,
    open_projection_history,
    read_credentials,
)
from fantasy_state.projection_history import Line
from fantasy_telemetry import configure, log_file

SERVICE = "fantasy-recorder"

RATED_WEEKS = 4

_logger = logging.getLogger(__name__)


def _anonymous() -> EspnHttpClient:
    # Not through the installation's cache, whose record beneath it would keep
    # a copy of each template read, megabytes every poll.
    return EspnHttpClient(credentials=None)


def _member() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials)


async def serve(
    *,
    anonymous: Callable[[], EspnHttpClient] = _anonymous,
    member: Callable[[], EspnHttpClient] = _member,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    reads, member_reads = anonymous(), member()
    history: SqliteProjectionHistory | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a file this build
                # cannot open would otherwise take the process with it.
                if history is None:
                    history = open_projection_history()
                await _poll(reads, member_reads, history)
            except (
                EspnTransportError,
                UnknownSchema,
                OSError,
                sqlite3.Error,
            ) as failure:
                # systemd stops restarting a unit that keeps failing, so a poll
                # lost to one of these must not take the process with it.
                _logger.warning("poll failed", extra={"detail": repr(failure)})
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        await reads.aclose()
        await member_reads.aclose()
        if history is not None:
            history.close()


async def _poll(
    reads: EspnHttpClient,
    member_reads: EspnHttpClient,
    history: SqliteProjectionHistory,
) -> None:
    state = await read_season_state(reads)
    season = state.season
    template = await read_template_projections(
        reads, season=season, first_week=state.scoring_period
    )
    # One time for the whole poll, so every change it finds shares the time
    # its poll is recorded at.
    at = time.time()
    periods = {
        **template.weeks,
        SEASON: template.season,
        REST_OF_SEASON: template.rest_of_season,
    }
    projections_changed = 0
    for period, lines in periods.items():
        projections_changed += history.record(
            season=season, scoring_period=period, lines=_stored(lines), at=at
        )
    statuses_changed = history.record_statuses(
        season=season, statuses=template.statuses, at=at
    )
    try:
        ratings_changed = await _record_ratings(
            member_reads, history, season=season, first=state.scoring_period, at=at
        )
    except (EspnTransportError, NotConfigured) as failure:
        _logger.warning("ratings unread", extra={"detail": repr(failure)})
        ratings_changed = None
    _logger.info(
        "polled",
        extra={
            "season": season,
            "scoring_period": state.scoring_period,
            "players": len(template.statuses),
            "projections_changed": projections_changed,
            "statuses_changed": statuses_changed,
            "ratings_changed": ratings_changed,
        },
    )


async def _record_ratings(
    member_reads: EspnHttpClient,
    history: SqliteProjectionHistory,
    *,
    season: int,
    first: int,
    at: float,
) -> int | None:
    """How many weeks' ratings changed, and nothing where none were read."""
    league = bound_league()
    if league is None:
        return None
    try:
        read_credentials()
    except NotConfigured:
        return None
    changed = 0
    for week in range(first, min(first + RATED_WEEKS, LAST_PROJECTED_WEEK + 1)):
        ratings = await read_positional_ratings(
            member_reads, season=season, league_id=league.league_id, scoring_period=week
        )
        if history.record_ratings(
            season=season,
            scoring_period=week,
            ratings=_canonical(ratings),
            at=at,
        ):
            changed += 1
    return changed


def _stored(lines: Mapping[int, ProjectionLine]) -> dict[int, Line]:
    return {
        player_id: (team, points, None if stats is None else _canonical(stats))
        for player_id, (team, points, stats) in lines.items()
    }


def _canonical(value: Any) -> str:
    """One spelling per value, so an unchanged block compares equal, including
    against rows kept before: another spelling would read every row as changed."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


async def _until_stopped() -> None:
    """Serve until SIGTERM, which systemd and the launcher stop it with.
    Python leaves that signal unhandled, which would skip `serve`'s cleanup
    and leave the history's write-ahead log beside it, where it would be read
    over any record put in its place."""
    serving = asyncio.ensure_future(serve())
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, serving.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        await serving


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(_until_stopped())
