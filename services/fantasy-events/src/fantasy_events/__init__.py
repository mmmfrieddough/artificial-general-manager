"""The Fantasy Events service.

It polls the league, notices what changed, and hands an event to whatever will
carry it to the agent.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable, Iterable

from espn_fantasy import (
    Transaction,
    read_league,
    read_pending_transactions,
    read_teams,
    read_transactions,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteEventCheckpoints,
    UnknownSchema,
    open_checkpoints,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .events import Deliver, executed_transactions
from .gateway import DeliveryFailed, configured_delivery

SERVICE = "fantasy-events"

TRANSACTIONS = "espn.transactions"
"""What the transaction history's checkpoints are kept under, before the league
it is reading is appended."""

POLL_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a waiver run to the millisecond, so this
has to catch a transition rather than be timed to one."""

FRESH = 0.0

OBSERVED = (read_league, read_teams, read_pending_transactions)
"""Read every poll and consumed by nothing. Deleting them as dead calls fails
no test and silently stops the league's waiver state reaching the record kept
beneath the cache."""

_logger = logging.getLogger(__name__)


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


async def serve(
    *,
    connect: Callable[[], EspnHttpClient] = open_connection,
    deliver: Deliver,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    http: EspnHttpClient | None = None
    checkpoints: SqliteEventCheckpoints | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a state file this
                # build cannot open would otherwise take the process with it.
                if http is None:
                    http = connect()
                if checkpoints is None:
                    checkpoints = open_checkpoints()
                await _poll(http, deliver, checkpoints)
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (
                EspnTransportError,
                OSError,
                UnknownSchema,
                sqlite3.Error,
            ) as failure:
                # systemd stops restarting a unit that keeps failing, so a
                # poll lost to one of these must not take the process with it.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        if http is not None:
            await http.aclose()
        if checkpoints is not None:
            checkpoints.close()


def transactions_source(installation: Installation) -> str:
    """The checkpoint name for one league's transaction history.

    The league and season are in the name because the subjects underneath it
    are one league's. Rebinding the installation would otherwise find the
    source established and every id in the new league unseen, and inject the
    whole of its history one turn at a time.
    """
    return f"{TRANSACTIONS}:{installation.season}:{installation.league_id}"


async def _poll(
    http: EspnHttpClient, deliver: Deliver, checkpoints: SqliteEventCheckpoints
) -> None:
    installation = read_installation()
    source = transactions_source(installation)
    where = {"season": installation.season, "league_id": installation.league_id}
    # First: a failure in one of the observed reads must not cost the detection.
    history = await read_transactions(http, **where, max_age=FRESH)
    if not checkpoints.established(source):
        checkpoints.establish(source, (record.transaction_id for record in history))
    else:
        await _announce(source, history, deliver, checkpoints)

    for read in OBSERVED:
        await read(http, **where, max_age=FRESH)


async def _announce(
    source: str,
    history: Iterable[Transaction],
    deliver: Deliver,
    checkpoints: SqliteEventCheckpoints,
) -> None:
    """Deliver what has not been delivered, checkpointing each as it lands.

    A failure stops the rest of this poll rather than working past it, so the
    order events reach the owner in is the order they happened.
    """
    for event in executed_transactions(history, checkpoints.delivered(source)):
        try:
            await deliver(event)
        except DeliveryFailed as failure:
            # The checkpoint stays where it is and the next poll offers this
            # event again. Nothing here distinguishes a refusal worth retrying
            # from one that is not: an injection is the same shape every time,
            # so a rejection is a fact about this installation rather than
            # about this event, and it will still be true for the next one.
            _logger.warning(
                "event undelivered",
                extra={"subject": event.subject, "detail": str(failure)},
            )
            return
        checkpoints.record(source, event.subject)


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # Before the loop, and fatal: a service that polls without being able to
    # speak checkpoints events nobody has heard, and each one it marks is
    # marked for good.
    asyncio.run(serve(deliver=configured_delivery()))
