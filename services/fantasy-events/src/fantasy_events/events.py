"""What the service noticed, and where it goes.

An event says what to go and look at rather than what to conclude: the turn it
wakes reloads state of its own.
"""

from collections.abc import Awaitable, Callable, Container, Iterable
from dataclasses import dataclass

from espn_fantasy import EXECUTED, Transaction

ENVELOPE_VERSION = 1
"""Bumped when a delivered event's fields change."""

TRANSACTION_EXECUTED = "transaction.executed"


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    subject: str
    """What the receiving turn should go and read."""

    scoring_period: int
    version: int = ENVELOPE_VERSION


type Deliver = Callable[[Event], Awaitable[None]]
"""How an event reaches the agent. Returning marks it delivered for good, so
anything short of that raises instead."""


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
