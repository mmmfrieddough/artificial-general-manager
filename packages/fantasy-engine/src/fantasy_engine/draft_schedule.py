"""The draft-day preparation jobs, derived from the settings in front of you.

Nothing about the draft's timing is safe to keep. The owner may move the date
until the room opens, and ESPN removes the schedule outright, rather than
restoring an earlier value, when the league is not full an hour ahead. So the
anchors below are a function of a live read taken this run, and a job whose
moment has already passed is due rather than gone.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, auto

REHEARSAL_LEAD = timedelta(days=7)
"""Far enough out that a refused league, an empty projection set, or a
role-gated write surfaces with a week left to do something about it."""

PRIMARY_LEAD = timedelta(hours=24)
"""The write that has to land. A full league can be rescheduled with less
warning than a reconciliation interval, which a board already written
survives and a board still pending does not."""

FINAL_MARGIN = timedelta(minutes=30)
"""Room ahead of the wall for one verification and one retry."""

OWNED_NAMESPACE = "agm"
"""Prefix marking a job this installation derived. The scheduler scopes jobs by
agent rather than by creator, so this is the whole of what separates the jobs
reconciliation may retire from the ones it must leave alone."""


class DraftPrepMode(Enum):
    REHEARSAL = "rehearsal"
    PRIMARY = "primary"
    FINAL = "final"


class DraftState(Enum):
    UNSCHEDULED = auto()
    """No start and no room-open time: a draft never scheduled, or one ESPN
    deleted. A live read cannot tell those apart, and neither is nothing to
    do."""

    SCHEDULED = auto()

    IN_PROGRESS = auto()
    """The board is closed to writes and preparation has nothing left to
    prepare."""

    COMPLETED = auto()


@dataclass(frozen=True, slots=True)
class DraftPrepJob:
    mode: DraftPrepMode
    at: datetime

    declaration_key: str
    """Create-or-converge identity. It names the league's one draft rather than
    a moment in it, so re-deriving after the owner moves the date carries the
    same job to the new time instead of leaving the old one behind."""

    due: bool
    """Its moment has passed, so it runs now rather than being scheduled. A
    draft first seen inside a week has no future rehearsal, and the board that
    run would have written is the reason the anchor exists."""


@dataclass(frozen=True, slots=True)
class DraftDay:
    state: DraftState
    jobs: tuple[DraftPrepJob, ...] = ()


def declaration_key(*, league_id: int, season: int, mode: DraftPrepMode) -> str:
    return f"{OWNED_NAMESPACE}.{league_id}.{season}.draft_prep.{mode.value}"


def derive_draft_day(
    *,
    date: datetime | None,
    available_date: datetime | None,
    in_progress: bool,
    drafted: bool,
    now: datetime,
    league_id: int,
    season: int,
) -> DraftDay:
    """Which preparation jobs the live settings call for.

    A caller converges the scheduler on what comes back and retires every owned
    key absent from it, so a moved draft is followed by re-derivation rather
    than by an edit, and a deleted one leaves nothing behind to fire.

    The flags close the window, never the clock: `in_progress` is a stored
    field that has been seen set before the scheduled start, and the boundary
    it stands for has no known expression in elapsed time.
    """
    if drafted:
        return DraftDay(DraftState.COMPLETED)
    if in_progress:
        return DraftDay(DraftState.IN_PROGRESS)
    if date is None or available_date is None:
        return DraftDay(DraftState.UNSCHEDULED)

    anchors = (
        (DraftPrepMode.REHEARSAL, date - REHEARSAL_LEAD),
        (DraftPrepMode.PRIMARY, date - PRIMARY_LEAD),
        (DraftPrepMode.FINAL, available_date - FINAL_MARGIN),
    )
    return DraftDay(
        DraftState.SCHEDULED,
        tuple(
            DraftPrepJob(
                mode=mode,
                at=at,
                declaration_key=declaration_key(
                    league_id=league_id, season=season, mode=mode
                ),
                due=at <= now,
            )
            for mode, at in anchors
        ),
    )
