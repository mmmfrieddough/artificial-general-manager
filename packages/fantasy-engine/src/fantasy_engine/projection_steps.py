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

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TypedDict

from .projection_model import DST, Defence, K, Kicker, Season, Unit
from .projection_update import Pending

GAP = 600.0
"""Seconds between two rewrites of one pass, at most."""

FULL = 30
"""Kickers, and D/ST lines, a full pass rewrites at least."""

OVER = 3.5 * 3600.0
"""Seconds after kickoff by which a game is over."""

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


def steps(
    season: Season,
    week: int,
    now: float,
    passes: list[Pass],
    inputs_at: Callable[[float], Ratings | None],
) -> Steps:
    """The steps still to come for each club whose game in `week` is over by
    `now`. `inputs_at` inverts the lines live at a time, or gives nothing
    where the history cannot."""
    over = {
        club: kickoff + OVER
        for (club, w), (_, _, kickoff) in season.game.items()
        if w == week and kickoff + OVER <= now
    }
    done = [p for p in passes if p.end + SETTLED <= now]
    states: dict[Pass, tuple[Ratings | None, Ratings | None]] = {}

    def around(p: Pass) -> tuple[Ratings | None, Ratings | None]:
        if p not in states:
            states[p] = (inputs_at(p.start - BEFORE), inputs_at(p.end + SETTLED))
        return states[p]

    def last_moving(moved: Callable[[Ratings, Ratings], bool]) -> Pass | None:
        for p in reversed(done):
            before, after = around(p)
            if before is not None and after is not None and moved(before, after):
                return p
        return None

    last_rerating = last_moving(rerated)
    last_kicker_rerating = last_moving(kickers_rerated)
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
        since = [p for p in done if p.start >= min(over.values())]
        intake = {
            club: next((p for p in since if p.start >= end), None)
            for club, end in over.items()
        }
        reviews, defence_reviews, rates = [], [], []
        for p in since:
            before, after = around(p)
            if before is None or after is None:
                continue
            if rerated(before, after):
                rates.append(p)
            if retyped(before, after, {c for c, q in intake.items() if q == p}):
                reviews.append(p)
            if len(moved_defences(before, after)) >= MOVED:
                defence_reviews.append(p)
        unread = any(None in around(p) for p in since)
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
                    typed_level=not (reviews or defence_reviews),
                    typed_defence=not defence_reviews,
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
