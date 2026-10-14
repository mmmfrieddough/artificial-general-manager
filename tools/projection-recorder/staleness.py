"""Whether each game's players' next-week projections have absorbed that game,
judged from a single read.

A read carries, per player: his team, last week's pregame projected targets
(ESPN keeps the played week's projection as it stood before kickoff), last
week's actual targets, and his projected targets for the coming weeks. Before
ESPN absorbs a game, the coming weeks' target shares follow last week's
projected shares; after, they lean toward the shares actually seen. Comparing
shares within a team strips out what moves a whole team.

ESPN absorbs every game already over when it runs a batch, so at any moment
the absorbed games are the earliest to finish. The verdict places one cut in
the finish order that best explains every game's evidence together.
"""

import math
import statistics
from dataclasses import dataclass

ABSORBED_MEAN = 3.5
"""Typical evidence of an absorbed game. An unabsorbed game's evidence is
standard normal by construction."""

FRESH_AT = 0.95
STALE_AT = 0.05

KICKER = 5
"""ESPN's position id for kickers, whose projections ESPN updates in a pass
after the one that absorbs the rest of their game."""


@dataclass(frozen=True)
class Line:
    team: int
    projected_last: float
    actual_last: float
    projected_next: float
    """Projected targets over the coming weeks."""


@dataclass(frozen=True)
class Game:
    id: str
    kickoff: float
    end: float | None
    """The final play's time, or None while the game is unfinished."""
    lines: tuple[Line, ...]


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
    """How strongly the coming weeks' target shares follow the shares actually
    seen, holding last week's projected shares fixed: the within-team partial
    correlation on the Fisher scale, standard normal when nothing was absorbed."""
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


def _log_ratio(z: float | None) -> float:
    return 0.0 if z is None else ABSORBED_MEAN * z - ABSORBED_MEAN**2 / 2


def verdicts(games: list[Game], now: float) -> dict[str, tuple[str, str]]:
    """A verdict and its reason for every game of one week, whose players'
    coming-week projections it describes.

    "not played": no result exists yet. "stale": the game is in play, so its
    result cannot be in the projections. "likely stale": it is over and the
    evidence says its result is not in them yet. "likely fresh": the first
    update carrying the result has landed; ESPN has sometimes added to it in a
    later pass. "settled": the week's last game has been absorbed too, by which
    point those later passes have landed. "unclear": the evidence cannot tell.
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
    ratios = [
        _log_ratio(evidence(list(g.lines)) if g.end is not None else None)
        for g in started
    ]
    prefix = [sum(ratios[:k]) for k in range(len(started) + 1)]
    weights = [math.exp(x - max(prefix)) for x in prefix]
    total = sum(weights)
    absorbed = [sum(weights[i + 1 :]) / total for i in range(len(started))]
    settled = (
        len(started) == len(games)
        and all(g.end is not None for g in started)
        and absorbed[-1] >= FRESH_AT
    )
    for g, p in zip(started, absorbed):
        if g.end is None:
            out[g.id] = ("stale", "in play")
        elif settled:
            out[g.id] = (
                "settled",
                f"the week's last game absorbed ({absorbed[-1]:.3f})",
            )
        elif p >= FRESH_AT:
            out[g.id] = ("likely fresh", f"P(absorbed)={p:.3f}")
        elif p <= STALE_AT:
            out[g.id] = ("likely stale", f"P(absorbed)={p:.3f}")
        else:
            out[g.id] = ("unclear", f"P(absorbed)={p:.3f}")
    return out


def for_position(verdict: tuple[str, str], position: int) -> tuple[str, str]:
    """A game's verdict as it applies to one of its players.

    Kickers have no targets to show their own update, and theirs comes in a
    later pass, so a first update says nothing about them until the week is
    settled.
    """
    if position == KICKER and verdict[0] == "likely fresh":
        return ("likely stale", "kickers update in a later pass")
    return verdict
