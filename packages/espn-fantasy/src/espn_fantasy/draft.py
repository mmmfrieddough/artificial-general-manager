"""The draft's schedule and its state, neither of which holds still."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class DraftSchedule:
    date: datetime | None
    """When the draft starts. Nothing where the league never scheduled one, and
    nothing where ESPN reset a schedule it had: the reset removes the field
    rather than restoring an earlier value, so this read cannot tell the two
    apart."""

    available_date: datetime | None
    """When the draft room opens, and when the schedule itself freezes. Read
    rather than computed from `date`, which it trails by an hour for a snake
    draft and equals for an autopick one, having no room to open."""

    draft_type: str
    """ESPN's own token, carrying the format and the mode together."""

    in_progress: bool
    """ESPN's flag for a running draft, and the only thing that says whether
    the board may still be written. It is a stored field rather than one
    derived from the schedule, and it has been seen set before the scheduled
    start, so no elapsed time substitutes for reading it."""

    drafted: bool


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def parse_draft_schedule(payload: Any) -> DraftSchedule:
    """Build the draft's schedule and state from `mSettings` and `mDraftDetail`.

    The two timestamps are read permissively and everything around them
    strictly. ESPN removes them outright when it resets a schedule, so their
    absence is a state the league can be in, where a missing sub-object is an
    unhonoured view.
    """
    payload = payload or {}
    settings = (payload.get("settings") or {}).get("draftSettings")
    detail = payload.get("draftDetail")
    if settings is None or detail is None:
        raise ValueError("no draft settings or draft detail")

    return DraftSchedule(
        date=_instant(settings.get("date")),
        available_date=_instant(settings.get("availableDate")),
        draft_type=settings["type"],
        in_progress=detail["inProgress"],
        drafted=detail["drafted"],
    )
