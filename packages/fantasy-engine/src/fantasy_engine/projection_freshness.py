"""Whether each game's players' projections for the weeks after it have
absorbed that game.

For each player the evidence needs his team, the targets and carries he was
projected for the played week (ESPN keeps that week's projection as it stood
before kickoff), the ones he actually saw, and the ones projected for him over
the coming weeks. Before ESPN absorbs a game, the coming weeks' shares follow
the played week's projected shares; after, they lean toward the shares
actually seen. Comparing shares within a team strips out what moves a whole
team.

A snapshot of the coming weeks taken just after a game's final whistle makes
that much sharper: from then until ESPN absorbs the game, its players' shares
barely move. A game with a usable snapshot is judged by the change since it,
and any other game by the one read alone.

ESPN absorbs every game already over when it runs a batch, so at any moment
the absorbed games are the earliest to finish. The verdict places one cut in
the finish order that best explains every game's evidence together.
"""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

type Verdict = Literal[
    "not played", "stale", "likely stale", "likely fresh", "settled", "unclear"
]
""""not played": no result exists yet. "stale": the game is in play, so its
result cannot be in the projections. "likely stale": it is over and the
evidence says its result is not in them yet. "likely fresh": the first update
carrying the result has landed; ESPN has sometimes added to it in the next
day's pass. "settled": the week's last game is absorbed too, by which point
every such addition seen so far had landed, so the projections can be counted
on. "unclear": the evidence cannot tell."""

ONE_READ = ((0.0, 1.15), (3.9, 1.5))
SNAPSHOT = ((0.0, 1.0), (7.1, 2.21))
"""Mean and spread of a game's evidence before and after ESPN absorbs it, for
each source, as measured over three weeks of recorded projections. Before its
batch a game's shares move only with news, which owes nothing to its results,
so a snapshot's unabsorbed shape is the correlation's null."""

SNAPSHOT_WINDOW = timedelta(hours=1)
"""How long after a game's final whistle a read still serves as its snapshot.
The soonest ESPN has absorbed a game is 2.2 hours after its final whistle."""

SURELY_IN_PLAY = timedelta(hours=2)
"""How long after kickoff a game with no known final whistle is taken to be in
play. None has finished in under 2.8 hours, and one still in play after this
shows the evidence of a game not absorbed, so the evidence decides."""

FRESH_AT = 0.95
STALE_AT = 0.05

KICKERS_MOVED = 0.75
"""The share of kickers whose games kicked off no later than a kicker's own
that must have moved since their snapshots before his counts as updated."""


@dataclass(frozen=True, slots=True)
class Line:
    """One player's targets, or one player's carries."""

    team: int
    projected_last: float
    actual_last: float
    projected_next: float
    """Projected over the coming weeks."""
    projected_then: float | None = None
    """Projected over the coming weeks in the game's snapshot."""


@dataclass(frozen=True, slots=True)
class Kicker:
    """One kicker's projected points for the coming weeks."""

    then: float
    """In the game's snapshot."""
    now: float


@dataclass(frozen=True, slots=True)
class Game:
    id: str
    kickoff: datetime
    end: datetime | None
    """The final whistle, where it is known."""
    targets: tuple[Line, ...]
    carries: tuple[Line, ...]
    snapshot: datetime | None = None
    """When the read behind each line's `projected_then` was taken."""
    kickers: tuple[Kicker, ...] = ()


def _in_play(game: Game, now: datetime) -> bool:
    return game.end is None and now - game.kickoff < SURELY_IN_PLAY


def _snapshotted(game: Game) -> bool:
    return (
        game.end is not None
        and game.snapshot is not None
        and game.end <= game.snapshot <= game.end + SNAPSHOT_WINDOW
    )


def _shares(lines: Sequence[Line]) -> list[tuple[float, float, float]]:
    totals = [
        sum(getattr(l, f) for l in lines) or 1.0
        for f in ("projected_last", "actual_last", "projected_next")
    ]
    return [
        (
            l.projected_last / totals[0],
            l.actual_last / totals[1],
            l.projected_next / totals[2],
        )
        for l in lines
        if l.projected_last or l.actual_last or l.projected_next
    ]


def _residual(ys: list[float], xs: list[float]) -> list[float]:
    mx, my = statistics.mean(xs), statistics.mean(ys)
    vx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / vx if vx else 0.0
    return [y - my - slope * (x - mx) for x, y in zip(xs, ys)]


def evidence(lines: Sequence[Line]) -> float | None:
    """How strongly the coming weeks' shares follow the shares actually seen,
    holding the played week's projected shares fixed: the within-team partial
    correlation on the Fisher scale."""
    rows = []
    for team in {l.team for l in lines}:
        shares = _shares([l for l in lines if l.team == team])
        if len(shares) < 3:
            continue
        means = [statistics.mean(s[i] for s in shares) for i in range(3)]
        rows += [tuple(s[i] - means[i] for i in range(3)) for s in shares]
    if len(rows) < 6:
        return None
    projected, actual, coming = zip(*rows)
    a = _residual(list(actual), list(projected))
    b = _residual(list(coming), list(projected))
    va, vb = sum(x * x for x in a), sum(y * y for y in b)
    if not va or not vb:
        return None
    r = max(min(sum(x * y for x, y in zip(a, b)) / (va * vb) ** 0.5, 0.999), -0.999)
    return math.atanh(r) * math.sqrt(max(len(rows) - 5, 1))


def change_evidence(lines: Sequence[Line]) -> float | None:
    """How strongly each player's change in coming-week share since the
    snapshot follows how far his share beat his projected one: the within-team
    correlation on the Fisher scale. Shares that have not moved at all are
    evidence too, so they score zero rather than nothing."""
    surprise: list[float] = []
    change: list[float] = []
    for team in {l.team for l in lines}:
        rows = [
            (l.projected_last, l.actual_last, l.projected_then, l.projected_next)
            for l in lines
            if l.team == team and l.projected_then is not None
        ]
        if len(rows) < 3:
            continue
        totals = [sum(r[i] for r in rows) or 1.0 for i in range(4)]
        xs = [r[1] / totals[1] - r[0] / totals[0] for r in rows]
        ys = [r[3] / totals[3] - r[2] / totals[2] for r in rows]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        surprise += [x - mx for x in xs]
        change += [y - my for y in ys]
    if len(surprise) < 6:
        return None
    vx, vy = sum(x * x for x in surprise), sum(y * y for y in change)
    if not vx or not vy:
        return 0.0
    r = sum(x * y for x, y in zip(surprise, change)) / (vx * vy) ** 0.5
    return math.atanh(max(min(r, 0.999), -0.999)) * math.sqrt(len(surprise) - 4)


def _combined(scores: Sequence[float | None]) -> float | None:
    found = [z for z in scores if z is not None]
    return sum(found) / math.sqrt(len(found)) if found else None


def game_evidence(game: Game) -> tuple[str, float | None]:
    """The game's evidence and its source, targets and carries each counted
    once. The snapshot and the one read share the same results, so a game is
    judged by one of them only."""
    if _snapshotted(game):
        z = _combined([change_evidence(game.targets), change_evidence(game.carries)])
        if z is not None:
            return ("snapshot", z)
    return ("one read", _combined([evidence(game.targets), evidence(game.carries)]))


def _log_density(z: float, shape: tuple[float, float]) -> float:
    mean, spread = shape
    return -math.log(spread) - ((z - mean) / spread) ** 2 / 2


def _log_ratio(source: str, z: float | None) -> float:
    if z is None:
        return 0.0
    not_absorbed, absorbed = SNAPSHOT if source == "snapshot" else ONE_READ
    (m0, s0), (m1, s1) = not_absorbed, absorbed
    # The absorbed shape is the wider, so below the point where the ratio
    # bottoms out it would climb back toward absorbed.
    z = max(z, (m1 * s0**2 - m0 * s1**2) / (s0**2 - s1**2))
    return _log_density(z, absorbed) - _log_density(z, not_absorbed)


def verdicts(games: Sequence[Game], now: datetime) -> dict[str, tuple[Verdict, str]]:
    """A verdict and its reason for every game of one played week, describing
    its players' projections for the weeks after it.

    A game whose own snapshot says a batch passed it over while absorbing
    games that finished after it is unclear, and the week does not settle
    around it.
    """
    out: dict[str, tuple[Verdict, str]] = {}
    for g in games:
        if g.kickoff > now:
            out[g.id] = ("not played", "not started")
        elif _in_play(g, now):
            out[g.id] = ("stale", "in play")
    # A game in play cannot have been absorbed, so the cut falls before it.
    # Finish order follows kickoff order: no game has finished after one that
    # kicked off half an hour or more after it. Games kicking off together
    # finish within an hour of each other, and no batch has come that soon
    # after a final whistle, so the cut falls between kickoffs.
    judged = sorted((g for g in games if g.id not in out), key=lambda g: g.kickoff)
    found = [game_evidence(g) for g in judged]
    ratios = [_log_ratio(source, z) for source, z in found]
    kickoffs = sorted({g.kickoff for g in judged})
    slot_ratios = [
        sum(r for g, r in zip(judged, ratios) if g.kickoff == k) for k in kickoffs
    ]
    prefix = [sum(slot_ratios[:k]) for k in range(len(kickoffs) + 1)]
    weights = [math.exp(x - max(prefix)) for x in prefix]
    total = sum(weights)
    absorbed = [sum(weights[kickoffs.index(g.kickoff) + 1 :]) / total for g in judged]
    passed_over = {
        g.id
        for g, (source, _), ratio, p in zip(judged, found, ratios, absorbed)
        if source == "snapshot"
        and p >= FRESH_AT
        and ratio <= math.log(STALE_AT / (1 - STALE_AT))
    }
    settled = not out and bool(judged) and absorbed[-1] >= FRESH_AT and not passed_over
    for g, (source, _), p in zip(judged, found, absorbed):
        if g.id in passed_over:
            out[g.id] = (
                "unclear",
                "its own snapshot says a later batch passed it over",
            )
        elif settled:
            out[g.id] = ("settled", "the week's last game is absorbed")
        elif p >= FRESH_AT:
            out[g.id] = ("likely fresh", f"{p:.0%} sure it is absorbed, by {source}")
        elif p <= STALE_AT:
            out[g.id] = (
                "likely stale",
                f"{1 - p:.0%} sure it is not absorbed, by {source}",
            )
        else:
            out[g.id] = ("unclear", f"{p:.0%} sure it is absorbed, by {source}")
    return out


def kicker_verdicts(
    games: Sequence[Game], now: datetime
) -> dict[str, tuple[Verdict, str]]:
    """Each game's verdict as it applies to its kickers.

    A kicker's projection follows his team's projected offense, and he has no
    targets or carries to show his own update. ESPN has mostly moved kickers
    in a pass after the one that reshuffles players within teams, and moved
    nearly all of them whenever it did, so once his game is likely fresh he is
    too if most kickers whose games were over by then have moved since their
    snapshots. Without those snapshots he is unclear until the week settles.
    """
    out = verdicts(games, now)
    for g in games:
        if out[g.id][0] != "likely fresh":
            continue
        kickers = [
            k
            for other in games
            if other.kickoff <= g.kickoff and _snapshotted(other)
            for k in other.kickers
        ]
        if not kickers:
            out[g.id] = ("unclear", "a kicker's own update comes in a later pass")
            continue
        moved = sum(abs(k.now - k.then) > 0.005 for k in kickers) / len(kickers)
        out[g.id] = (
            ("likely fresh", f"{moved:.0%} of kickers moved")
            if moved >= KICKERS_MOVED
            else ("unclear", f"only {moved:.0%} of kickers moved")
        )
    return out
