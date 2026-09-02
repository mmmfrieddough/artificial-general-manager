"""What the service noticed, and where it goes.

An event says what to go and look at rather than what to conclude: the turn it
wakes reloads authoritative state, so anything decided here would be a second
opinion formed from older data.
"""

import logging
from collections.abc import Callable, Container, Iterable
from dataclasses import asdict, dataclass

from espn_fantasy import Transaction

ENVELOPE_VERSION = 1
"""Bumped when a delivered event's fields change, so a receiver reading an
older shape can say so rather than misread it."""

TRANSACTION_EXECUTED = "transaction.executed"

EXECUTED = "EXECUTED"
"""ESPN's own token for a record that describes something that happened. The
history carries every stage, so without this a withdrawn claim and an offer
nobody has answered both read as news."""

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    subject: str
    """What the receiving turn should go and read."""

    scoring_period: int
    version: int = ENVELOPE_VERSION


type Deliver = Callable[[Event], None]
"""How an event reaches the agent."""


def record_only(event: Event) -> None:
    """Where events go until the release's delivery semantics are established.

    Waking the agent needs an answer about whether a turn can run without
    speaking, which nothing here can assume, so this stands in the one place a
    real delivery would sit.
    """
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
