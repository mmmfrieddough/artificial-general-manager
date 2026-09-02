"""Event observation: what is read, how often, and how the views agree."""

from .cadence import (
    POLL_INTERVALS,
    MonitoredSource,
    ScheduledCheck,
    scheduled_checks,
)
from .correlation import (
    Move,
    MoveSide,
    MoveStage,
    Observation,
    activity_moves,
    correlate,
    transaction_moves,
)

__all__ = [
    "POLL_INTERVALS",
    "MonitoredSource",
    "Move",
    "MoveSide",
    "MoveStage",
    "Observation",
    "ScheduledCheck",
    "activity_moves",
    "correlate",
    "scheduled_checks",
    "transaction_moves",
]


def main() -> None:
    raise NotImplementedError
