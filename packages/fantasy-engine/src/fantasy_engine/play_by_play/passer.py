"""Infer who leads the offense from the dropbacks already seen."""

from collections import Counter
from collections.abc import Iterable, Mapping
from math import log

import numpy as np

from ..nfl_model import ShortRuns, Snapshot
from ..projection_model import QB
from ..promoted_passer import LEAD_PASSER
from .parameters import Array, Fit


def short_runs(dropbacks: Counter[int], runners: Iterable[int]) -> ShortRuns:
    """Supply one club's dropbacks and third- and fourth-and-one designed
    runs from a single game. Allow a lone trick pass, but skip a possible
    change of QB or a partial recording with too little evidence."""
    leaders = dropbacks.most_common(2)
    if (
        not leaders
        or leaders[0][1] < LEAD_PASSER
        or (len(leaders) > 1 and leaders[1][1] > 1)
    ):
        return ()
    passer = leaders[0][0]
    return tuple((passer, passer == runner) for runner in runners)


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


CENTER = np.array([0.64, 0.025, 0.075, 7.0])
SCALE = np.array([0.03, 0.006, 0.015, 0.55])


def scramble_shift(carries: float, yards: float) -> float:
    """Log odds adjustment to the situation's scramble rate per dropback."""
    if carries <= 0:
        return 0.0
    average = min(6, max(0, yards / carries))
    shift = -0.2 + 0.32 * (average - 4) + 0.48 * log(carries / 3)
    return min(0.65, max(-1.4, shift))


def relief_shift(starter: Array, prior: Mapping[int, float], fit: Fit) -> Array:
    """Completion, interception, sack, and depth shifts are relative to the
    starter. The scramble shift replaces the starter's entirely."""
    rates = starter[[1, 20, 64, 3]] / starter[0]
    rates = np.where(rates > 0, rates, CENTER)
    x = (rates - CENTER) / SCALE
    started = prior.get(0, 0) >= LEAD_PASSER
    if started and all(k in prior for k in (1, 20, 64, 3)):
        own = np.array([prior[k] for k in (1, 20, 64, 3)]) / prior[0]
        a, b, c, d = fit["known_relief"].T
        pred = a + b * x + c + d * (own - CENTER) / SCALE
    else:
        a, b = fit["relief"].T
        pred = a + b * x

    def effects(values: Array) -> Array:
        c, pick, sack, yards = values.clip(0.001)
        # A completion is conditional on avoiding a pick. A deeper throw
        # itself reduces completion probability, so offset that part.
        depth = yards / c / 5
        complete = np.log(c / max(0.001, 1 - pick - c)) + 0.35 * depth
        return np.array([complete, np.log(pick), np.log(sack), depth])

    scramble = (
        scramble_shift(prior[23], prior[24])
        if started and 23 in prior and 24 in prior
        else 0.0
    )
    return np.append((effects(pred) - effects(rates)).clip(-1.3, 1.3), scramble)
