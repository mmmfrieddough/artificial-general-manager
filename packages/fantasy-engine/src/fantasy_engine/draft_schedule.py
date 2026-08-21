"""The draft-day preparation jobs, derived from the live draft settings.

The draft's timing is the owner's to move and ESPN's to delete, so nothing here
is carried between runs: the anchors are a function of the timestamps passed in
this time.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, auto

REHEARSAL_LEAD = timedelta(days=7)
"""Far enough out that a refused league, an empty projection set, or a
role-gated write surfaces with a week left to do something about it."""

PRIMARY_LEAD = timedelta(hours=24)
"""The write that has to land. A full league can be rescheduled with less
warning than a reconciliation interval gives, and a board already written
survives that where a pending one does not."""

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
    """No start and no room-open time. A draft nobody has scheduled and a
    draft whose schedule was deleted arrive identically."""

    SCHEDULED = auto()

    IN_PROGRESS = auto()
    """The board is closed to writes."""

    COMPLETED = auto()


@dataclass(frozen=True, slots=True)
class DraftPrepJob:
    mode: DraftPrepMode
    at: datetime

    declaration_key: str
    """Create-or-converge identity. It names the league's one draft rather than
    a moment in it, so re-deriving after the owner moves the date carries the
    same job to the new time instead of leaving the old one behind."""


@dataclass(frozen=True, slots=True)
class DraftDay:
    state: DraftState

    jobs: tuple[DraftPrepJob, ...] = ()
    """What the scheduler should hold, and by omission what it should drop."""

    elapsed: tuple[DraftPrepMode, ...] = ()
    """Anchors already behind the moment, reported rather than scheduled: a job
    at a past instant would fire again on every derivation."""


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
    """Which preparation jobs the live settings still call for.

    The flags close the window, never the clock. ESPN has been seen setting
    `in_progress` before the scheduled start, so no comparison of `now` against
    the timestamps substitutes for reading them.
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
            )
            for mode, at in anchors
            if at > now
        ),
        tuple(mode for mode, at in anchors if at <= now),
    )
