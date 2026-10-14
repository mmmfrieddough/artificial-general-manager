"""Whether each game's players' next-week projections have absorbed that game.

A read carries, per player: his team, last week's pregame projected targets
and carries (ESPN keeps the played week's projection as it stood before
kickoff), last week's actual targets and carries, and his projected targets
and carries for the coming weeks. Before ESPN absorbs a game, the coming
weeks' shares follow last week's projected shares; after, they lean toward the
shares actually seen. Comparing shares within a team strips out what moves a
whole team.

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
from dataclasses import dataclass

ONE_READ = ((0.0, 1.15), (3.9, 1.5))
SNAPSHOT = ((0.0, 1.0), (7.1, 2.21))
"""Mean and spread of a game's evidence before and after ESPN absorbs it, as
the recorder's log has measured them for each source. Before its batch a
game's shares move only with news, which owes nothing to its results, so a
snapshot's unabsorbed shape is the correlation's null."""

SNAPSHOT_WINDOW = 3600
"""How long after a game's final whistle a read still serves as its snapshot.
The soonest ESPN has absorbed a game is 2.2 hours after its final whistle."""

FRESH_AT = 0.95
STALE_AT = 0.05

KICKER = 5
"""ESPN's position id for kickers."""

KICKERS_MOVED = 0.75
"""The share of kickers whose games ended no later than a kicker's own that
must have moved since their snapshots before his counts as updated."""


@dataclass(frozen=True)
class Line:
    """One player's targets, or one player's carries."""

    team: int
    projected_last: float
    actual_last: float
    projected_next: float
    """Projected over the coming weeks."""
    projected_then: float | None = None
    """Projected over the coming weeks in the game's snapshot."""


@dataclass(frozen=True)
class Kicker:
    """One kicker's projected points for the coming weeks."""

    then: float
    """In the game's snapshot."""
    now: float


@dataclass(frozen=True)
class Game:
    id: str
    kickoff: float
    end: float | None
    """The final play's time, or None while the game is unfinished."""
    targets: tuple[Line, ...]
    carries: tuple[Line, ...]
    snapshot: float | None = None
    """When the read behind each line's `projected_then` was taken."""
    kickers: tuple[Kicker, ...] = ()


def _snapshotted(game: Game) -> bool:
    return (
        game.end is not None
        and game.snapshot is not None
        and game.end <= game.snapshot <= game.end + SNAPSHOT_WINDOW
    )


def _shares(lines: list[Line]) -> list[tuple[float, float, float]]:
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


def evidence(lines: list[Line]) -> float | None:
    """How strongly the coming weeks' shares follow the shares actually seen,
    holding last week's projected shares fixed: the within-team partial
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


def change_evidence(lines: list[Line]) -> float | None:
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


def _combined(scores: list[float | None]) -> float | None:
    found = [z for z in scores if z is not None]
    return sum(found) / math.sqrt(len(found)) if found else None


def game_evidence(game: Game) -> tuple[str, float | None]:
    """The game's evidence and its source, targets and carries each counted
    once. The snapshot and the one read share the same results, so a game is
    judged by one of them only."""
    if _snapshotted(game):
        z = _combined(
            [change_evidence(list(game.targets)), change_evidence(list(game.carries))]
        )
        if z is not None:
            return ("snapshot", z)
    return (
        "one read",
        _combined([evidence(list(game.targets)), evidence(list(game.carries))]),
    )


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


def verdicts(games: list[Game], now: float) -> dict[str, tuple[str, str]]:
    """A verdict and its reason for every game of one week, whose players'
    coming-week projections it describes.

    "not played": no result exists yet. "stale": the game is in play, so its
    result cannot be in the projections. "likely stale": it is over and the
    evidence says its result is not in them yet. "likely fresh": the first
    update carrying the result has landed; ESPN has sometimes added to it in
    the next day's pass. "settled": the week's last game is absorbed too, by
    which point every such addition seen so far had landed; it is the one
    verdict drawn from evidence that is not hedged, so there is a point at
    which the projections can be counted on. "unclear": the evidence cannot
    tell, including a game whose own snapshot says it was passed over by a
    batch that absorbed games after it.
    """
    out: dict[str, tuple[str, str]] = {}
    started = sorted(
        (g for g in games if g.kickoff <= now),
        key=lambda g: g.end if g.end is not None else math.inf,
    )
    for g in games:
        if g.kickoff > now:
            out[g.id] = ("not played", "not started")
    # A game still in play cannot have been absorbed; it sorts last and adds
    # no evidence either way.
    found = [game_evidence(g) if g.end is not None else ("", None) for g in started]
    ratios = [_log_ratio(source, z) for source, z in found]
    prefix = [sum(ratios[:k]) for k in range(len(started) + 1)]
    weights = [math.exp(x - max(prefix)) for x in prefix]
    total = sum(weights)
    absorbed = [sum(weights[i + 1 :]) / total for i in range(len(started))]
    passed_over = {
        g.id
        for g, (source, _), ratio, p in zip(started, found, ratios, absorbed)
        if source == "snapshot"
        and p >= FRESH_AT
        and ratio <= math.log(STALE_AT / (1 - STALE_AT))
    }
    settled = (
        len(started) == len(games)
        and all(g.end is not None for g in started)
        and absorbed[-1] >= FRESH_AT
        and not passed_over
    )
    for g, (source, _), p in zip(started, found, absorbed):
        if g.end is None:
            out[g.id] = ("stale", "in play")
        elif g.id in passed_over:
            out[g.id] = (
                "unclear",
                "its own snapshot says a later batch passed it over",
            )
        elif settled:
            out[g.id] = (
                "settled",
                f"the week's last game absorbed ({absorbed[-1]:.3f})",
            )
        elif p >= FRESH_AT:
            out[g.id] = ("likely fresh", f"P(absorbed)={p:.3f}, {source}")
        elif p <= STALE_AT:
            out[g.id] = ("likely stale", f"P(absorbed)={p:.3f}, {source}")
        else:
            out[g.id] = ("unclear", f"P(absorbed)={p:.3f}, {source}")
    return out


def kicker_verdicts(games: list[Game], now: float) -> dict[str, tuple[str, str]]:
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
        assert g.end is not None
        kickers = [
            k
            for other in games
            if other.end is not None and other.end <= g.end and _snapshotted(other)
            for k in other.kickers
        ]
        if not kickers:
            out[g.id] = ("unclear", "no snapshots to show the kickers' own pass")
            continue
        moved = sum(abs(k.now - k.then) > 0.005 for k in kickers) / len(kickers)
        out[g.id] = (
            ("likely fresh", f"{moved:.0%} of kickers moved")
            if moved >= KICKERS_MOVED
            else ("unclear", f"only {moved:.0%} of kickers moved")
        )
    return out
