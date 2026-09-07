"""What the service noticed, and where it goes.

An event says what to go and look at rather than what to conclude: the turn it
wakes reloads state of its own.
"""

import logging
from collections.abc import Awaitable, Callable, Container, Iterable
from dataclasses import asdict, dataclass

from espn_fantasy import EXECUTED, Transaction

ENVELOPE_VERSION = 1
"""Bumped when a delivered event's fields change."""

TRANSACTION_EXECUTED = "transaction.executed"

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    subject: str
    """What the receiving turn should go and read."""

    scoring_period: int
    version: int = ENVELOPE_VERSION


type Deliver = Callable[[Event], Awaitable[None]]
"""How an event reaches the agent. Raising leaves the event undelivered and its
checkpoint where it was."""


async def record_only(event: Event) -> None:
    """Log the event and claim it delivered. What an installation with no
    Gateway to reach falls back to."""
    _logger.info("event detected", extra={"event": asdict(event)})


def executed_transactions(
    history: Iterable[Transaction], seen: Container[str]
) -> tuple[Event, ...]:
    """Events for executed transactions `seen` does not already hold.

    Marking one seen is the caller's, and belongs after it has gone somewhere:
    an event dropped between here and delivery is not re-emitted.
    """
    return tuple(
        Event(
            kind=TRANSACTION_EXECUTED,
            subject=record.transaction_id,
            scoring_period=record.scoring_period,
        )
        for record in history
        if record.status == EXECUTED and record.transaction_id not in seen
    )
