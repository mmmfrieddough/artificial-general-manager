"""Which of ESPN's update steps have reached its lines for each club's last
game, read from the history of its projections.

ESPN takes a game in at the first full pass that starts after the game ends:
a run of rewrites to the weeks still to come that touches most kickers and
D/ST lines. That pass moves the club's shares and volume. Its rates move at
the first pass that re-rates the league's defences, and its typed level and
the touchdown number of the defence it faced at the week's review, the pass
that moves the defences' numbers off their common rescaling. That review often
types no club level afresh, and an earlier pass that does type one has
reviewed the clubs' levels already. A club taken in after the week's review, as
the Monday-night game's are on Tuesday, is reviewed by the pass that takes it
in. Most full passes re-rate every kicker's skill against the league's kicks,
and the history shows which did.
"""

import math
import statistics
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict
from zoneinfo import ZoneInfo

from .projection_model import (
    DST,
    HOME,
    Defence,
    Inputs,
    K,
    Kicker,
    Row,
    Season,
    State,
    Unit,
    clean_rows,
)
from .projection_update import Pending, _on_grid

GAP = 600.0
"""Seconds between two rewrites of one pass, at most."""

FULL = 30
"""Kickers, and D/ST lines, a full pass rewrites at least."""

SETTLED = 90.0
"""Seconds after a pass's last rewrite at which its lines are read."""

BEFORE = 1.0
"""Seconds before a pass's first rewrite at which the lines it found are read:
the read that first saw it holds some of its rewrites already."""

MOVED = 8
"""The fewest defences, or kickers, whose numbers move when a pass re-rates or
re-types them all."""


class Ratings(TypedDict):
    """What `steps` reads of a moment's inputs."""

    units: dict[tuple[int, int], Unit]
    defs: dict[int, Defence]
    kickers: dict[tuple[int, int], Kicker]


def ratings_of(inputs: Inputs) -> Ratings:
    return Ratings(
        units=inputs["units"], defs=inputs["defs"], kickers=inputs["kickers"]
    )


@dataclass(frozen=True, slots=True)
class Change:
    """A rewrite of one player's projection for one week, when the history
    first saw it."""

    player_id: int
    week: int
    seen_at: float


@dataclass(frozen=True, slots=True)
class Pass:
    start: float
    end: float


@dataclass(frozen=True, slots=True)
class Steps:
    """What a moment's lines hold of the played week's games."""

    at: float
    """The moment: `now`, or just before a pass not yet settled then, which may
    still be writing its lines."""

    pending: dict[int, Pending | None]
    """By club whose game is over, the steps still to come, or nothing where
    the history cannot tell."""

    held: frozenset[int]
    """Defences whose completion number the last re-rating left where it was,
    as ESPN holds one it typed."""

    last_intake: float | None
    """When the last full pass started, which set the league's TD scale."""

    last_rerating: float | None
    """When the last pass that re-rated the defences started."""

    last_kicker_rerating: float | None
    """When the last pass that re-rated the kickers' skill started."""


def full_passes(changes: Iterable[Change], season: Season) -> list[Pass]:
    """Every full pass among the rewrites, oldest first. Only rewrites of the
    weeks after the one in progress count."""
    events = sorted(
        (change.seen_at, change.player_id)
        for change in changes
        if change.week > season.week_in_progress(change.seen_at)
    )
    runs: list[list[tuple[float, int]]] = []
    for event in events:
        if runs and event[0] - runs[-1][-1][0] <= GAP:
            runs[-1].append(event)
        else:
            runs.append([event])
    passes = []
    for run in runs:
        kickers = {player for _, player in run if season.pos(player) == K}
        defences = {player for _, player in run if season.pos(player) == DST}
        if len(kickers) >= FULL and len(defences) >= FULL:
            passes.append(Pass(run[0][0], run[-1][0]))
    return passes


def rerated(before: Ratings, after: Ratings) -> bool:
    """Whether the defences' yardage numbers were re-rated between the two."""
    moved = sum(
        abs(after["defs"][o]["dR"] - d["dR"]) > 1e-6
        for o, d in before["defs"].items()
        if "dR" in d and "dR" in after["defs"].get(o, {})
    )
    return moved >= MOVED


def kickers_rerated(before: Ratings, after: Ratings) -> bool:
    """Whether the kickers' skill was re-rated between the two."""
    moved = sum(
        abs(after["kickers"][k]["q"] - kin["q"]) > 1e-6
        for k, kin in before["kickers"].items()
        if k in after["kickers"]
    )
    return moved >= MOVED


def retyped(before: Ratings, after: Ratings, taken_in: Iterable[int]) -> bool:
    """Whether ESPN visibly reviewed typed club levels between the two: a level
    typed afresh for a club whose game the pass did not take in."""
    taken = set(taken_in)
    old, new = _levels(before), _levels(after)
    return any(
        club not in taken and _typed(level) and abs(level - old.get(club, level)) > 2e-6
        for club, level in new.items()
    )


def moved_defences(before: Ratings, after: Ratings) -> set[int]:
    """Defences whose touchdown number moved off the common rescaling that
    the most defences share."""
    shared = sorted(
        o
        for o, d in before["defs"].items()
        if "D" in d and "D" in after["defs"].get(o, {})
    )
    x = [before["defs"][o]["D"] for o in shared]
    y = [after["defs"][o]["D"] for o in shared]
    unchanged = sum(abs(b - a) < 3e-7 for a, b in zip(x, y, strict=True))
    best = (0, 1.0, 0.0)
    if unchanged < MOVED:
        for i in range(len(shared)):
            for j in range(i + 1, len(shared)):
                if abs(x[i] - x[j]) < 1e-3:
                    continue
                slope = (y[i] - y[j]) / (x[i] - x[j])
                if not 0.85 < slope < 1.15:
                    continue
                offset = y[i] - slope * x[i]
                on = sum(
                    abs(b - offset - slope * a) < 3e-7
                    for a, b in zip(x, y, strict=True)
                )
                if on > best[0]:
                    best = (on, slope, offset)
    _, slope, offset = best
    return {
        o
        for o, a, b in zip(shared, x, y, strict=True)
        if abs(b - offset - slope * a) > 3e-7
    }


@dataclass(frozen=True, slots=True)
class Verdicts:
    """What a full pass did, read across it."""

    rerated: bool
    """It re-rated the defences' yardage numbers."""

    kickers_rerated: bool
    """It re-rated the kickers' skill."""

    reviewed: bool
    """It moved defences' touchdown numbers off their common rescaling: the
    week's review."""

    retyped: bool
    """It typed a club level afresh for a club it did not take in."""


NOMINAL_M = 1.1
"""A drive multiplier, where only its size matters: the home term moves a
club's difference between two weeks by the rescaling times its multiplier."""

M_SPREAD = 0.35
"""How far a club's drive multiplier sits from `NOMINAL_M` at most."""

SCALE_SPREAD = 0.005
"""How far one pass rescales the defences' touchdown numbers at most, for
when the lines do not show it."""

SHIFT_TOL = 0.03
"""The least change in a club's touchdowns, off the change most clubs share,
that ESPN typed rather than what a rescaling leaves."""

TENTH_TOL = 0.006
"""How near whole tenths a typed level's change sits once rescaled."""

REVIEW_SHARE = 0.3
REVIEW_LEAST = 3
"""The share of idle clubs, and the fewest, whose two weeks the review moves
apart: it writes the numbers of many defences, and each such write reaches
the clubs facing it."""

ONE_WEEK_REVIEW = 12
"""The fewest idle clubs whose one week moves off the common change at a
review: a review that types club levels alone moves far fewer."""

REVIEW_ZONE = ZoneInfo("America/New_York")
"""Where the day ESPN reviews the week's lines, its Monday, is told."""


def line_verdicts(
    season: Season,
    before: State,
    after: State,
    weeks: Sequence[int],
    taken: Collection[int],
) -> Verdicts:
    """What a pass did, read from the lines of one or two later weeks just
    before and after it, `taken` the clubs it took in. A fit from so few weeks
    leaves constants free that move between reads, so nothing here is fitted:
    each statistic compares a line with itself, or a club's two weeks with
    each other."""
    rows_before, *_ = clean_rows(season, before, weeks)
    rows_after, *_ = clean_rows(season, after, weeks)
    idle = _idle(rows_before, rows_after, set(taken))
    reviewed, shifts, exact = (
        _two_weeks(idle, weeks) if len(weeks) == 2 else _one_week(idle)
    )
    return Verdicts(
        rerated=len(_carriers_moved(season, before, after)) >= MOVED,
        kickers_rerated=len(_kickers_moved(season, before, after)) >= MOVED,
        reviewed=reviewed,
        retyped=any(_on_tenths(shift, exact) for shift in shifts),
    )


def _carriers_moved(season: Season, before: State, after: State) -> set[int]:
    """Defences faced by a carrier whose yards per carry moved: his own number
    and the defence's are its only terms, and both move only at a rate
    pass."""

    def per_carry(state: State) -> dict[tuple[int, int], tuple[int, float]]:
        return {
            (player, w): (club, stats[24] / stats[23])
            for (player, w), (_, club, stats, _) in state.items()
            if player > 0 and season.pos(player) != K and club and stats.get(23, 0) > 0
        }

    then, now = per_carry(before), per_carry(after)
    return {
        season.game[(now[key][0], key[1])][0]
        for key in then.keys() & now.keys()
        if abs(now[key][1] - then[key][1]) > 1e-6
        and (now[key][0], key[1]) in season.game
    }


def _kickers_moved(season: Season, before: State, after: State) -> set[int]:
    """Kickers whose skill moved, read off one line: his make rate from 40 to
    49 yards is his skill less a fixed drop."""

    def skill(state: State) -> dict[tuple[int, int], float]:
        return {
            (player, w): stats[77] / stats[78]
            for (player, w), (_, _, stats, _) in state.items()
            if season.pos(player) == K and stats.get(78, 0) > 0
        }

    then, now = skill(before), skill(after)
    return {
        key[0] for key in then.keys() & now.keys() if abs(now[key] - then[key]) > 1e-6
    }


def _idle(
    before: Mapping[tuple[int, int], Row],
    after: Mapping[tuple[int, int], Row],
    taken: set[int],
) -> dict[int, dict[int, tuple[Row, Row]]]:
    """By club the pass did not take in, then week, its rows before and after
    the pass, where one passer is listed in both: a club's level and
    multiplier hold across such a pass unless it is reviewed."""
    idle: dict[int, dict[int, tuple[Row, Row]]] = {}
    for (club, w), row in before.items():
        later = after.get((club, w))
        if club not in taken and later is not None and later["qb"] == row["qb"]:
            idle.setdefault(club, {})[w] = (row, later)
    return idle


def _two_weeks(
    idle: Mapping[int, Mapping[int, tuple[Row, Row]]], weeks: Sequence[int]
) -> tuple[bool, list[float], bool]:
    """Whether the review moved defences' numbers, from how the difference
    between each idle club's two weeks moved; each idle club's level change
    off the common one; and whether nothing was rescaled, which makes those
    changes exact. A club's two weeks face two defences, so a write to either
    moves their difference, while a rescaling moves every difference alike
    and a level typed afresh moves none."""
    first, second = weeks
    # Each club's difference between its weeks before and after the pass, the
    # difference of its venues, and its two weeks' touchdowns summed before
    # and after.
    moves: list[tuple[float, float, int, float, float]] = []
    for by_week in idle.values():
        if first in by_week and second in by_week:
            (r1, a1), (r2, a2) = by_week[first], by_week[second]
            if r1["qb"] == r2["qb"]:
                moves.append(
                    (
                        r1["td"] - r2["td"],
                        a1["td"] - a2["td"],
                        r1["h"] - r2["h"],
                        r1["td"] + r2["td"],
                        a1["td"] + a2["td"],
                    )
                )
    seen, scale = _scale([(d0, d1) for d0, d1, dh, _, _ in moves if dh == 0])
    if seen < 2:
        scale, slack = 1.0, SCALE_SPREAD
    else:
        slack = 0.0
    hits = 0
    levels = []
    for d0, d1, dh, before, after in moves:
        off = d1 - scale * d0 - HOME * NOMINAL_M * dh * (1 - scale)
        allowed = (
            2e-6
            + HOME * M_SPREAD * abs(dh) * abs(1 - scale)
            + slack * (abs(d0) + HOME * (NOMINAL_M + M_SPREAD) * abs(dh))
        )
        if abs(off) > allowed:
            hits += 1
        else:
            levels.append(0.5 * (after - scale * before))
    common = _common(levels)
    shifts = (
        []
        if common is None
        else [v - common for v in levels if abs(v - common) > SHIFT_TOL]
    )
    reviewed = hits >= max(REVIEW_LEAST, REVIEW_SHARE * len(moves))
    return reviewed, shifts, common == 0.0 and scale == 1.0


def _one_week(
    idle: Mapping[int, Mapping[int, tuple[Row, Row]]],
) -> tuple[bool, list[float], bool]:
    """The same from one week, where a defence's write and a club's level
    typed afresh both move the club's touchdowns off the common change, so a
    review shows only in how many clubs moved."""
    changes = [
        later["td"] - row["td"]
        for by_week in idle.values()
        for row, later in by_week.values()
    ]
    common = _common(changes)
    shifts = (
        changes
        if common is None
        else [v - common for v in changes if abs(v - common) > SHIFT_TOL]
    )
    return len(shifts) >= ONE_WEEK_REVIEW, shifts, common == 0.0


def _scale(pairs: list[tuple[float, float]]) -> tuple[int, float]:
    """The factor most same-venue clubs' week differences share across a pass,
    which is the defences' common rescaling, with how many share it."""
    best = (0, 1.0)
    for s in [1.0] + [d1 / d0 for d0, d1 in pairs if abs(d0) > 0.05]:
        n = sum(abs(d1 - s * d0) < 2e-6 for d0, d1 in pairs)
        if n > best[0] or (n == best[0] and abs(s - 1) < abs(best[1] - 1)):
            best = (n, s)
    return best


def _on_tenths(change: float, exact: bool) -> bool:
    """A level change of whole tenths: exactly where nothing was rescaled,
    else within what the rescaling leaves."""
    return abs(change) > SHIFT_TOL and _on_grid(
        change, 0.1, 2e-6 if exact else TENTH_TOL
    )


def _common(changes: list[float]) -> float | None:
    """The change most clubs share: zero where two or more are exactly
    unchanged, else the middle of the largest crowd, or nothing where no two
    agree."""
    if sum(abs(v) < 1e-6 for v in changes) >= 2:
        return 0.0
    best: tuple[int, float | None] = (1, None)
    for v in changes:
        near = [x for x in changes if abs(x - v) < SHIFT_TOL / 3]
        if len(near) > best[0]:
            best = (len(near), statistics.median(near))
    return best[1]


def steps(
    season: Season,
    week: int,
    now: float,
    passes: list[Pass],
    inputs_at: Callable[[float], Ratings | None],
    lines_at: Callable[[float], State | None] | None = None,
) -> Steps:
    """The steps still to come for each club whose game in `week` is over by
    `now`. `inputs_at` inverts the lines live at a time, or gives nothing
    where the history cannot. Given `lines_at`, which gives the lines
    themselves, each pass is read from those instead, as `line_verdicts`
    does. Read that way, the lines cannot show a review merged into the pass
    that takes in most of the week's games, so with `lines_at` the typed steps
    also land at the first full pass after all games are final in a week
    ending on Monday. By then ESPN has reviewed the week."""
    over = {
        club: end
        for (club, w), end in season.finals.items()
        if w == week and end <= now
    }
    done = [p for p in passes if p.end + SETTLED <= now]
    since = [p for p in done if p.start >= min(over.values(), default=math.inf)]
    intake = {
        club: next((p for p in since if p.start >= end), None)
        for club, end in over.items()
    }
    states: dict[Pass, tuple[Ratings | None, Ratings | None]] = {}

    def around(p: Pass) -> tuple[Ratings | None, Ratings | None]:
        if p not in states:
            states[p] = (inputs_at(p.start - BEFORE), inputs_at(p.end + SETTLED))
        return states[p]

    later = list(range(week + 1, season.last_week + 1))[:2]
    cache: dict[Pass, Verdicts | None] = {}

    def verdicts(p: Pass) -> Verdicts | None:
        if p not in cache:
            taken = {c for c, q in intake.items() if q == p}
            if lines_at is not None:
                old, new = lines_at(p.start - BEFORE), lines_at(p.end + SETTLED)
                cache[p] = (
                    None
                    if old is None or new is None
                    else line_verdicts(season, old, new, later, taken)
                )
            else:
                before, after = around(p)
                cache[p] = (
                    None
                    if before is None or after is None
                    else Verdicts(
                        rerated=rerated(before, after),
                        kickers_rerated=kickers_rerated(before, after),
                        reviewed=len(moved_defences(before, after)) >= MOVED,
                        retyped=retyped(before, after, taken),
                    )
                )
        return cache[p]

    def last_moving(moved: Callable[[Verdicts], bool]) -> Pass | None:
        for p in reversed(done):
            found = verdicts(p)
            if found is not None and moved(found):
                return p
        return None

    last_rerating = last_moving(lambda v: v.rerated)
    last_kicker_rerating = last_moving(lambda v: v.kickers_rerated)
    held: frozenset[int] = frozenset()
    if last_rerating is not None:
        before, after = around(last_rerating)
        if before is not None and after is not None:
            held = frozenset(
                o
                for o, d in before["defs"].items()
                if "dC" in d
                and "dC" in after["defs"].get(o, {})
                and abs(after["defs"][o]["dC"] - d["dC"]) < 1e-9
            )
    pending: dict[int, Pending | None] = {}
    if over:
        found = {p: verdicts(p) for p in since}
        unread = None in found.values()
        read = [(p, v) for p, v in found.items() if v is not None]
        rates = [p for p, v in read if v.rerated]
        reviewed = any(v.reviewed for _, v in read)
        retyped_afresh = any(v.retyped for _, v in read)
        last = season.kickoffs[week][1]
        monday = datetime.fromtimestamp(last, REVIEW_ZONE).weekday() == 0
        if (
            lines_at is not None
            and monday
            and all(club in over for club, w in season.game if w == week)
        ):
            last_end = max(over.values())
            reviewed = reviewed or any(p.start >= last_end for p in since)
        for club, first in intake.items():
            if first is None:
                pending[club] = Pending(
                    shares=True, rates=True, typed_level=True, typed_defence=True
                )
            elif unread:
                pending[club] = None
            else:
                pending[club] = Pending(
                    shares=False,
                    rates=not any(p.start >= first.start for p in rates),
                    typed_level=not (retyped_afresh or reviewed),
                    typed_defence=not reviewed,
                )
    return Steps(
        at=min([now, *(p.start - BEFORE for p in passes if p not in done)]),
        pending=pending,
        held=held,
        last_intake=done[-1].start if done else None,
        last_rerating=None if last_rerating is None else last_rerating.start,
        last_kicker_rerating=(
            None if last_kicker_rerating is None else last_kicker_rerating.start
        ),
    )


def _typed(level: float) -> bool:
    return abs(level * 10 - round(level * 10)) < 2e-5


def _levels(inputs: Ratings) -> dict[int, float]:
    """Each club's touchdown level, from the unit that carries one."""
    levels: dict[int, float] = {}
    for (club, _), unit in inputs["units"].items():
        level = unit.get("a")
        if unit.get("weeks_fit") and level is not None:
            levels[club] = level
    return levels
