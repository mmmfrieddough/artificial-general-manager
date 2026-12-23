"""The Fantasy Events service.

It reads what the recorder kept since it last looked, notices what wakes the
agent, and hands a message saying so to whatever will carry it to the agent.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fantasy_state import (
    LEAGUE,
    Cursor,
    NotConfigured,
    SqliteEventCursors,
    SqliteHistory,
    UnknownSchema,
    open_cursors,
    open_history,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .events import Deliver, Wake, wake_for
from .gateway import SERVICE, DeliveryFailed, configured_delivery

CHECK_INTERVAL = 1.0
"""Seconds between looks at the history, each one short query."""

RETRY_INTERVAL = 15.0
"""Seconds until the next look after one that could not be made or whose message
did not land."""

SETTLE_TIME = 2.0
"""Seconds the history has to hold still before it is announced. A poll keeps
each of its reads as it lands, and one announced partway would wake the agent
again for the rest."""

_logger = logging.getLogger(__name__)


async def serve(
    *,
    deliver: Deliver,
    checks: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    """Check until the process is stopped, or `checks` times where a caller
    limits it."""
    history: SqliteHistory | None = None
    cursors: SqliteEventCursors | None = None
    made = 0
    try:
        while True:
            wait = RETRY_INTERVAL
            try:
                # Here rather than before the loop, because a file this build
                # cannot open would otherwise take the process with it.
                if history is None:
                    history = open_history(readonly=True)
                if cursors is None:
                    cursors = open_cursors()
                if await _check(history, cursors, deliver, now=now()):
                    wait = CHECK_INTERVAL
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (OSError, UnknownSchema, sqlite3.Error) as failure:
                # systemd stops restarting a unit that keeps failing, so a check
                # lost to one of these must not take the process with it.
                _logger.warning("check failed", extra={"detail": str(failure)})
            made += 1
            if checks is not None and made >= checks:
                return
            await sleep(wait)
    finally:
        if history is not None:
            history.close()
        if cursors is not None:
            cursors.close()


async def _check(
    history: SqliteHistory,
    cursors: SqliteEventCursors,
    deliver: Deliver,
    *,
    now: datetime,
) -> bool:
    """Announce what the history kept since the last look, and say whether
    nothing is left to retry."""
    installation = read_installation()
    league = {"season": installation.season, "league_id": installation.league_id}
    latest = history.latest_attempt()
    # An attempt dated ahead of the clock is not waited on, or a clock set back
    # would hold every event until it caught up.
    if latest is None or 0 <= now.timestamp() - latest.finished_at < SETTLE_TIME:
        return True
    reached = Cursor(latest.attempt_id, latest.finished_at)
    cursor = cursors.cursor(**league)
    kept = None if cursor is None else history.attempt(cursor.attempt_id)
    if cursor is None or kept is None or kept.finished_at != cursor.finished_at:
        # A league's first read keeps everything already there, so a cursor
        # starts past one that read it whole rather than announcing that. One
        # whose attempt this history does not hold was taken in another file.
        read = history.last_attempt(source=LEAGUE, at=latest.attempt_id)
        if (
            read is not None
            and read.outcome == "read"
            and (read.scope or {}).get("league_id") == installation.league_id
        ):
            cursors.advance(**league, cursor=reached)
        return True
    if reached == cursor:
        return True
    wake = wake_for(
        history,
        installation,
        after=cursor.attempt_id,
        until=latest.attempt_id,
        seen_at=now,
    )
    if wake is not None and not await _delivered(wake, deliver):
        return False
    cursors.advance(**league, cursor=reached)
    return True


async def _delivered(wake: Wake, deliver: Deliver) -> bool:
    """Whether `wake` landed."""
    try:
        await deliver(wake)
    except DeliveryFailed as failure:
        # Nothing here distinguishes a refusal worth retrying from one that is
        # not: an injection is the same shape every time, so a rejection is a
        # fact about this installation rather than about this message, and it
        # will still be true for the next one.
        _logger.warning(
            "activity undelivered", extra={"key": wake.key, "detail": str(failure)}
        )
        return False
    return True


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # Before the loop, and fatal: a service that checks without being able to
    # speak advances past events nobody has heard, and each one is passed for
    # good.
    asyncio.run(serve(deliver=configured_delivery()))
