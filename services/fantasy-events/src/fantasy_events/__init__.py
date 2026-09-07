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
    NotConfigured,
    SqliteEventCheckpoints,
    UnknownSchema,
    open_checkpoints,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .events import Deliver, executed_transactions, record_only
from .gateway import DeliveryFailed, configured_delivery
from .gateway import NotConfigured as GatewayNotConfigured

SERVICE = "fantasy-events"

TRANSACTIONS = "espn.transactions"
"""The source name the transaction history's checkpoint is kept under."""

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
    deliver: Deliver | None = None,
    checkpoints: SqliteEventCheckpoints | None = None,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    http: EspnHttpClient | None = None
    if deliver is None:
        deliver = _configured_deliver()
    own_checkpoints = checkpoints is None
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
        if own_checkpoints and checkpoints is not None:
            checkpoints.close()


def _configured_deliver() -> Deliver:
    """The Gateway, or the log where this installation cannot reach one.

    An installation with no token configured still polls and still keeps its
    checkpoints. What it cannot do is speak, and that is worth saying once at
    startup rather than once per event.
    """
    try:
        return configured_delivery()
    except GatewayNotConfigured as absent:
        _logger.warning("delivering to the log", extra={"detail": str(absent)})
        return record_only


async def _poll(
    http: EspnHttpClient, deliver: Deliver, checkpoints: SqliteEventCheckpoints
) -> None:
    installation = read_installation()
    where = {"season": installation.season, "league_id": installation.league_id}
    # First: a failure in one of the observed reads must not cost the detection.
    history = await read_transactions(http, **where, max_age=FRESH)
    if not checkpoints.established(TRANSACTIONS):
        checkpoints.establish(
            TRANSACTIONS, (record.transaction_id for record in history)
        )
    else:
        await _announce(history, deliver, checkpoints)

    for read in OBSERVED:
        await read(http, **where, max_age=FRESH)


async def _announce(
    history: Iterable[Transaction],
    deliver: Deliver,
    checkpoints: SqliteEventCheckpoints,
) -> None:
    """Deliver what has not been delivered, checkpointing each as it lands.

    A failure stops the rest of this poll rather than working past it, so the
    order events reach the owner in is the order they happened.
    """
    for event in executed_transactions(history, checkpoints.delivered(TRANSACTIONS)):
        try:
            await deliver(event)
        except DeliveryFailed as failure:
            # The checkpoint stays where it is and the next poll offers this
            # event again, whether or not the Gateway called it retryable: a
            # rejection before admission ran no turn either way.
            _logger.warning(
                "event undelivered",
                extra={"subject": event.subject, "detail": str(failure)},
            )
            return
        checkpoints.record(TRANSACTIONS, event.subject)


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(serve())
