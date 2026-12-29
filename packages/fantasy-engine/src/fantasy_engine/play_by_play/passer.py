"""Infer who leads the offense from the dropbacks already seen."""

from ..nfl_model import Snapshot
from ..projection_model import QB


def active_passer(snapshot: Snapshot, side: int, starter: int) -> int:
    """The observed replacement, or zero to keep the projected order."""
    plays = snapshot.opportunities[side]
    if not plays:
        recent = snapshot.recent_passers[side]
        if len(recent) >= 2 and recent[-1] == recent[-2] != starter:
            return recent[-1]
        return 0

    active = previous = starter
    for play in plays[snapshot.passer_start[side] :]:
        qb = play.passer or play.sack
        if snapshot.positions.get(qb) != QB:
            continue
        # A single short-yardage dropback can be a package play by the backup.
        if qb in (starter, previous) or play.distance > 2 or starter in play.missing:
            active = qb
        previous = qb
    return active if active != starter else 0
