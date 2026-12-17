"""The touchdown inputs carried from the last read that pins them, for when
too few later weeks remain to invert them: ESPN's rules step each club's
drive multiplier and computed level for every game taken in, and each
defence's number at every pass that takes games in, and what the rules leave
(levels typed afresh, defence writes, game edits, multipliers typed afresh,
and each linked group's floating constant) is solved from the lines of the
weeks that remain."""

import collections
import copy
import itertools
import math
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from .projection_model import (
    HOME,
    Inversion,
    Row,
    Season,
    State,
    TouchdownInputs,
    clean_rows,
    invert,
)
from .projection_steps import BEFORE, GAP, OVER, SETTLED, Pass, Ratings
from .projection_update import Game, _league_drives, _on_grid, _wmean

LATER_WEEKS = 4
"""The fewest weeks after the played one whose lines pin ESPN's touchdown
inputs down: with three the fit has no row to spare, and is singular or nearly
so at most moments."""

EXPLAINED = 1e-5
"""A value the rules or the carried inputs explain, in TDs."""

GRID = 1e-7
"""How near tenths a level typed afresh sits, read from exact lines."""

TYPED = 1e-6
"""How near tenths a level sits that is typed, and so held until a review."""

SEED = 3e-3
"""How far a defence may sit from the league rule's rescaling and still seed
the fit of the lines' own rescaling."""

STEP_LIMIT = 6
"""Whole steps a typed defence write moves, at most."""

SWITCH = 8
"""Typed multipliers enough that all of them following the rule from a pass
on, as at the season's switch from typed values to results, is worth
trying."""

type ClubRow = tuple[int, int, float, int]
"""A clean club-week as the solve reads it: club, defence faced, touchdowns,
and home side."""

type Sheet = Mapping[int, Sequence[Game]]
"""By club, the games ESPN has taken in, in week order."""


@dataclass
class Club:
    m: float
    """The drive multiplier."""

    a: float
    """The touchdown level."""

    m_typed: bool
    """Whether the multiplier is typed, and so held through games."""

    drives: list[float]
    """ESPN's drive count in each game taken in, in order."""

    tds: list[float]
    """Offensive touchdowns in each game taken in."""

    @property
    def a_typed(self) -> bool:
        return _on_grid(self.a, 0.1, TYPED)

    def m_rule(self, drives: Sequence[float] | None = None) -> float:
        return _wmean(self.drives if drives is None else drives) / 10.0

    def a_rule(
        self, m: float | None = None, drives: Sequence[float] | None = None
    ) -> float:
        counts = self.drives if drives is None else drives
        per_drive = [t / d for t, d in zip(self.tds, counts, strict=True)]
        return 10.0 * (self.m if m is None else m) * _wmean(per_drive)


@dataclass
class Touchdowns:
    """The touchdown inputs at one moment."""

    clubs: dict[int, Club]
    D: dict[int, float]
    """Each defence's touchdown number."""

    taken: frozenset[tuple[int, int]]
    """(club, week) of every game taken in."""

    league: tuple[float, float] | None
    """The league's drives per game over 10, and ten times its touchdowns per
    drive, over the games taken in."""

    scale_on: bool | None
    """Whether passes that take games in rescale the defence numbers by the
    league's drives; nothing until one has shown it."""


@dataclass
class Carried:
    state: Touchdowns
    """The inputs once the rules have stepped them, the defence numbers not
    yet carried."""

    seeds: list[tuple[float, float]]
    """Candidate (slope, offset) maps of the defence numbers."""

    a_rule: dict[int, float]
    """Each club's computed level by the rule."""


def sheet_of(games: Mapping[int, Mapping[int, Game]], taken_at: float) -> Sheet:
    """By club, the games over by `taken_at`, which a pass starting then takes
    in, in week order."""
    return {
        club: [weeks[w] for w in sorted(weeks) if weeks[w].over_at <= taken_at]
        for club, weeks in games.items()
    }


def _taken(sheet: Sheet) -> frozenset[tuple[int, int]]:
    return frozenset((c, g.week) for c, games in sheet.items() for g in games)


def _league(sheet: Sheet) -> tuple[float, float] | None:
    return _league_drives({c: {g.week: g for g in gs} for c, gs in sheet.items()})


def anchored(found: Inversion, sheet: Sheet) -> Touchdowns:
    """The touchdown inputs of a read that pins them, with each club's drive
    table checked against its multiplier: one a whole drive weight off the
    public counts marks the game ESPN counted a drive differently."""
    # A club's starter has the most weeks, and a unit with fewer than the TD
    # fit needs has its level and multiplier from its own few rows.
    fit: dict[int, tuple[int, float, float]] = {}
    for (c, _), unit in found["units"].items():
        level, m, weeks = unit.get("a"), unit.get("m"), unit["weeks_fit"]
        if level is not None and m is not None and weeks > fit.get(c, (0,))[0]:
            fit[c] = (weeks, level, m)
    by_club = {c: (level, m) for c, (_, level, m) in fit.items()}
    clubs: dict[int, Club] = {}
    for c, games in sheet.items():
        drives = [float(g.drives) for g in games]
        tds = [float(g.passing_tds + g.rushing_tds) for g in games]
        if c not in by_club:
            if games:
                club = Club(_wmean(drives) / 10.0, 0.0, False, drives, tds)
                club.a = club.a_rule()
                clubs[c] = club
            continue
        a, m = by_club[c]
        m_typed = False
        if drives:
            n = len(drives)
            delta = (m - _wmean(drives) / 10.0) * 10.0 * n * (n + 1) / 2.0
            j = round(delta)
            fixed = list(drives)
            if 1 <= abs(j) <= n:
                fixed[abs(j) - 1] += 1.0 if j > 0 else -1.0
            # A multiplier typed on hundredths can sit a whole drive weight
            # from the rule by chance; only the level tells the two apart.
            confirmed = (
                10.0 * m * _wmean([t / d for t, d in zip(tds, fixed, strict=True)])
            )
            if abs(delta) < 1e-4:
                pass
            elif (
                abs(delta - j) < 1e-3
                and 1 <= abs(j) <= n
                and (not _on_grid(m, 0.01, 2e-7) or abs(confirmed - a) < EXPLAINED)
            ):
                drives[:] = fixed
            elif _on_grid(m, 0.01, 2e-7):
                m_typed = True
            else:
                # Off the rule and off the hundredths, the fit could not tell
                # this club apart: its level is read from its own rows with
                # the rule's multiplier.
                m = _wmean(drives) / 10.0
                levels = [
                    r["td"] - m * (found["defs"][r["opp"]]["D"] + HOME * r["h"])
                    for (cc, _), r in found["rows"].items()
                    if cc == c and "D" in found["defs"].get(r["opp"], {})
                ]
                if levels:
                    a = statistics.median(levels)
        club = Club(m, a, m_typed, drives, tds)
        if not club.a_typed and drives and abs(club.a_rule() - a) > EXPLAINED:
            # A typed multiplier hides the drive table; a computed level
            # under it shows it.
            for v in _multiplier_variants(club):
                if v and abs(club.a_rule(m, v) - a) < EXPLAINED:
                    club.drives = v
                    break
        clubs[c] = club
    numbers = {o: d["D"] for o, d in found["defs"].items() if "D" in d}
    return Touchdowns(clubs, numbers, _taken(sheet), _league(sheet), None)


def carry(prev: Touchdowns, sheet: Sheet) -> Carried:
    """The rules from `prev` to `sheet`: each game newly taken in steps its
    club's multiplier and computed level."""
    clubs = {
        c: replace(cl, drives=list(cl.drives), tds=list(cl.tds))
        for c, cl in prev.clubs.items()
    }
    taken = _taken(sheet)
    new = taken - prev.taken
    took: set[int] = set()
    by_week = {c: {g.week: g for g in games} for c, games in sheet.items()}
    for c, w in sorted(new, key=lambda cw: cw[1]):
        game = by_week[c][w]
        cl = clubs.setdefault(c, Club(1.0, 0.0, False, [], []))
        cl.drives.append(float(game.drives))
        cl.tds.append(float(game.passing_tds + game.rushing_tds))
        took.add(c)
    a_rule: dict[int, float] = {}
    for c, cl in clubs.items():
        if c in took and not cl.m_typed:
            cl.m = cl.m_rule()
        if cl.drives:
            a_rule[c] = cl.a_rule()
        if c in took and not cl.a_typed and cl.drives:
            cl.a = cl.a_rule()
    league = _league(sheet) if new else prev.league
    seeds = [(1.0, 0.0)]
    if new and prev.league and league:
        s = prev.league[0] / league[0]
        seeds.append((s, prev.league[1] * s - league[1]))
    state = Touchdowns(clubs, dict(prev.D), taken, league, prev.scale_on)
    return Carried(state, seeds, a_rule)


def club_rows(rows: Mapping[tuple[int, int], Row]) -> list[ClubRow]:
    """Each clean club-week as the solve reads it."""
    return [(c, r["opp"], r["td"], r["h"]) for (c, _), r in sorted(rows.items())]


def solve(carried: Carried, rows: Sequence[ClubRow]) -> Touchdowns:
    """The inputs at the carried moment that explain `rows` with the fewest
    changes the rules do not make. Where most multipliers are typed, the
    reading where they all follow the rule from now on competes."""
    typed = [c for c, cl in carried.state.clubs.items() if cl.m_typed and cl.drives]
    base, score = _solve_once(copy.deepcopy(carried), rows)
    if len(typed) < SWITCH:
        return base
    alt = copy.deepcopy(carried)
    for c in typed:
        cl = alt.state.clubs[c]
        cl.m_typed = False
        cl.m = cl.m_rule()
        alt.a_rule[c] = cl.a_rule()
    switched, alt_score = _solve_once(alt, rows)
    return switched if alt_score > score else base


def _fit_rescaling(
    carried: Carried, rows: Sequence[ClubRow]
) -> tuple[float, float, bool]:
    """The defence numbers' common map at a pass that takes games in: among
    the rows of clubs whose level the rules give, the map near a seed that
    holds the most defences exactly, and whether it is the league's."""
    st = carried.state
    cands = [
        (o, st.D[o], (td - st.clubs[c].a) / st.clubs[c].m - HOME * h)
        for c, o, td, h in rows
        if c in st.clubs and o in st.D
    ]
    best: tuple[tuple[int, bool, float], float, float, int] | None = None
    for i, (s0, c0) in enumerate(carried.seeds):
        near = [(o, x, v) for o, x, v in cands if abs(v - s0 * x - c0) < SEED]
        options = [(s0, c0)]
        for (o1, x1, v1), (o2, x2, v2) in itertools.combinations(near, 2):
            if o1 != o2 and abs(x1 - x2) > 1e-3:
                slope = (v1 - v2) / (x1 - x2)
                options.append((slope, v1 - slope * x1))
        for slope, off in options:
            devs: dict[int, float] = {}
            for o, x, v in cands:
                d = abs(v - slope * x - off)
                if d < EXPLAINED:
                    devs[o] = min(d, devs.get(o, 1.0))
            key = (len(devs), i == (1 if st.scale_on else 0), -sum(devs.values()))
            if best is None or key > best[0]:
                best = (key, slope, off, i)
    assert best is not None
    return best[1], best[2], best[3] == 1


def _components[R: tuple[Any, ...]](rows: Iterable[R]) -> list[list[R]]:
    """The groups of rows that clubs and defences link."""
    parent: dict[tuple[str, int], tuple[str, int]] = {}

    def find(x: tuple[str, int]) -> tuple[str, int]:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    listed = list(rows)
    for r in listed:
        a, b = find(("c", r[0])), find(("o", r[1]))
        if a != b:
            parent[a] = b
    groups: dict[tuple[str, int], list[R]] = collections.defaultdict(list)
    for r in listed:
        groups[find(("c", r[0]))].append(r)
    return list(groups.values())


def _propagate(
    rows: Sequence[tuple[int, int, float]],
    m: Mapping[int, float],
    res: Sequence[float],
) -> tuple[dict[int, float], dict[int, float], list[int]]:
    """A particular solution of res = x_c + m_c z_o over one group, its first
    defence at 0: by club x, by defence z, and the rows that do not close."""
    adj: dict[tuple[str, int], list[int]] = collections.defaultdict(list)
    for i, (c, o, _) in enumerate(rows):
        adj[("c", c)].append(i)
        adj[("o", o)].append(i)
    x: dict[int, float] = {}
    z: dict[int, float] = {rows[0][1]: 0.0}
    queue = [("o", rows[0][1])]
    used: set[int] = set()
    bad: list[int] = []
    while queue:
        node = queue.pop()
        for i in adj[node]:
            if i in used:
                continue
            used.add(i)
            c, o, _ = rows[i]
            if c in x and o in z:
                if abs(x[c] + m[c] * z[o] - res[i]) > EXPLAINED:
                    bad.append(i)
            elif o in z:
                x[c] = res[i] - m[c] * z[o]
                queue.append(("c", c))
            else:
                z[o] = (res[i] - x[c]) / m[c]
                queue.append(("o", o))
    return x, z, bad


def _score_gauge(
    x: Mapping[int, float],
    z: Mapping[int, float],
    m: Mapping[int, float],
    a0: Mapping[int, float],
    a_rule: Mapping[int, float],
    step: float,
) -> tuple[float, float]:
    """The group's shift k that the rules and the typed grids explain best,
    with its score: a level held or at its rule, a defence number carried, a
    level typed afresh on tenths, a defence written in whole steps."""
    cands = {0.0}
    for c, v in x.items():
        cands.add(v / m[c])
        if c in a_rule:
            cands.add((a0[c] + v - a_rule[c]) / m[c])
        for j in range(-12, 13):
            cands.add((a0[c] + v - (round(a0[c] * 10) + j) / 10.0) / m[c])
    for v in z.values():
        cands.add(-v)
        for j in range(-STEP_LIMIT, STEP_LIMIT + 1):
            if j:
                cands.add(j * step - v)

    def score(k: float) -> float:
        s = 0.0
        for c, v in x.items():
            a = a0[c] + v - m[c] * k
            if abs(a - a0[c]) < EXPLAINED or (
                c in a_rule and abs(a - a_rule[c]) < EXPLAINED
            ):
                s += 1.0
            elif _on_grid(a, 0.1, GRID):
                s += 0.9
            else:
                s -= 0.5
        for v in z.values():
            d = v + k
            if abs(d) < EXPLAINED:
                s += 1.0
            elif (
                abs(d / step - round(d / step)) < EXPLAINED / step
                and abs(round(d / step)) <= STEP_LIMIT
            ):
                s += 0.6
        return s

    best = max(cands, key=lambda k: (round(score(k), 6), -abs(k)))
    return best, score(best)


def _multiplier_variants(club: Club) -> list[list[float]]:
    """The drive tables a computed multiplier may follow: the club's, and
    each with one game a drive off."""
    out = [list(club.drives)]
    for j in range(len(club.drives)):
        for d in (-1.0, 1.0):
            v = list(club.drives)
            v[j] += d
            out.append(v)
    return out


type Refit = tuple[float, float, list[float] | None, bool]
"""A club's multiplier and level read afresh, the drive table it follows if
the rule gives it, and whether it is typed."""


def _refit_multiplier(
    club: Club, rows: Sequence[tuple[int, float, int]], D: Mapping[int, float]
) -> Refit | None:
    """A club's multiplier and level read from its own rows with its
    opponents' numbers as carried, kept only where the rules or the typed
    grids explain both. With three rows or more, any two may carry it, the
    third facing a defence written."""
    found = _refit_rows(club, rows, D)
    if found is None and len(rows) >= 3:
        for sub in itertools.combinations(rows, len(rows) - 1):
            found = _refit_rows(club, list(sub), D)
            if found is not None:
                break
    return found


def _refit_rows(
    club: Club, rows: Sequence[tuple[int, float, int]], D: Mapping[int, float]
) -> Refit | None:
    pts = [(td, D[o] + HOME * h) for o, td, h in rows if o in D]
    if len({round(x, 9) for _, x in pts}) < 2:
        return None
    n = len(pts)
    mx = sum(x for _, x in pts) / n
    my = sum(td for td, _ in pts) / n
    sxx = sum((x - mx) ** 2 for _, x in pts)
    m = sum((x - mx) * (td - my) for td, x in pts) / sxx
    a = my - m * mx
    if max(abs(td - a - m * x) for td, x in pts) > EXPLAINED or abs(m - club.m) < 1e-6:
        return None
    variants = [v for v in _multiplier_variants(club) if v]
    for drives in variants:
        if abs(club.m_rule(drives) - m) < 1e-6 and (
            _on_grid(a, 0.1, GRID) or abs(a - club.a_rule(m, drives)) < EXPLAINED
        ):
            return m, a, drives, False
    if _on_grid(m, 0.01, 2e-7):
        if _on_grid(a, 0.1, GRID):
            return m, a, None, True
        for drives in variants:
            if abs(a - club.a_rule(m, drives)) < EXPLAINED:
                return m, a, drives, True
    return None


def _refit_one_row(club: Club, td: float, x: float) -> Refit | None:
    """A club's multiplier and level from one row against a defence whose
    number other rows pin: the multipliers the rules or the hundredths allow
    whose level then lands on tenths or on the rule, where exactly one does."""
    exact = 1e-7
    variants = [v for v in _multiplier_variants(club) if v]
    found: dict[float, Refit] = {}
    for v in variants:
        m = club.m_rule(v)
        a = td - m * x
        if _on_grid(a, 0.1, exact) or abs(a - club.a_rule(m, v)) < exact:
            found.setdefault(round(m, 7), (m, a, v, False))
    for j in range(70, 171):
        m = j / 100.0
        if round(m, 7) in found:
            continue
        a = td - m * x
        if _on_grid(a, 0.1, exact):
            found[round(m, 7)] = (m, a, None, True)
            continue
        for v in variants:
            if abs(a - club.a_rule(m, v)) < exact:
                found[round(m, 7)] = (m, a, v, True)
                break
    if round(club.m, 7) in found:
        return found[round(club.m, 7)]
    return next(iter(found.values())) if len(found) == 1 else None


type Solved = tuple[float, dict[int, float], dict[int, float], tuple[ClubRow, ...]]
"""A solve's score, by club its level, by defence its number, and the rows
it set aside."""


def _solve_component(
    rows: Sequence[tuple[int, int, float]],
    res: Sequence[float],
    m: Mapping[int, float],
    a0: Mapping[int, float],
    D_prior: Mapping[int, float],
    a_rule: Mapping[int, float],
    step: float,
) -> tuple[float, dict[int, float], dict[int, float], tuple[int, ...]]:
    """One linked group of rows: a cycle that does not close sets one row
    aside."""
    options: list[tuple[dict[int, float], dict[int, float], tuple[int, ...]]] = []
    x, z, bad = _propagate(rows, m, res)
    nodes = len({c for c, _, _ in rows}) + len({o for _, o, _ in rows})
    if not bad:
        options.append((x, z, ()))
    else:
        for i in range(len(rows)):
            sub = list(rows[:i]) + list(rows[i + 1 :])
            if not sub:
                continue
            xs, zs, still = _propagate(sub, m, list(res[:i]) + list(res[i + 1 :]))
            if not still and len(xs) + len(zs) == nodes:
                options.append((xs, zs, (i,)))
        if not options:
            options.append((x, z, tuple(bad)))
    best: tuple[float, dict[int, float], dict[int, float], tuple[int, ...]] | None
    best = None
    for xs, zs, dropped in options:
        k, sc = _score_gauge(xs, zs, m, a0, a_rule, step)
        sc -= len(dropped)
        if best is None or sc > best[0]:
            levels = {c: a0[c] + v - m[c] * k for c, v in xs.items()}
            numbers = {o: D_prior[o] + v + k for o, v in zs.items()}
            best = (sc, levels, numbers, dropped)
    assert best is not None
    return best


def _decompose(
    rows: Sequence[ClubRow],
    clubs: Mapping[int, Club],
    D_prior: Mapping[int, float],
    a_rule: Mapping[int, float],
    step: float,
) -> Solved:
    """The sparsest changes explaining one linked group's rows under the
    clubs' multipliers as given. A row off where its club's and its
    defence's other rows are not is a game edit, and may be set aside."""
    m = {c: clubs[c].m for c, _, _, _ in rows}
    a0 = {c: clubs[c].a for c, _, _, _ in rows}
    tri = [(c, o, td - m[c] * HOME * h) for c, o, td, h in rows]
    res = [td - a0[c] - m[c] * (D_prior[o] + HOME * h) for c, o, td, h in rows]
    by_c: dict[int, list[int]] = collections.defaultdict(list)
    by_o: dict[int, list[int]] = collections.defaultdict(list)
    for i, (c, o, _, _) in enumerate(rows):
        by_c[c].append(i)
        by_o[o].append(i)
    isolated = [
        i
        for i, (c, o, _, _) in enumerate(rows)
        if abs(res[i]) > EXPLAINED
        and len(by_c[c]) + len(by_o[o]) > 2
        and all(abs(res[j]) < EXPLAINED for j in by_c[c] + by_o[o] if j != i)
    ]
    drop_sets: list[tuple[int, ...]] = [()] + [(i,) for i in isolated]
    if len(isolated) > 1:
        drop_sets.append(tuple(isolated))
    best: Solved | None = None
    for drop in drop_sets:
        keep = [i for i in range(len(rows)) if i not in drop]
        total = -0.5 * len(drop)
        levels: dict[int, float] = {}
        numbers: dict[int, float] = {}
        aside = [rows[i] for i in drop]
        indexed = [(tri[i][0], tri[i][1], tri[i][2], i) for i in keep]
        for comp in _components(indexed):
            idx = [r[3] for r in comp]
            sc, lv, nb, dr = _solve_component(
                [tri[i] for i in idx],
                [res[i] for i in idx],
                m,
                a0,
                D_prior,
                a_rule,
                step,
            )
            total += sc
            levels.update(lv)
            numbers.update(nb)
            aside += [rows[idx[j]] for j in dr]
        if best is None or total > best[0] + 1e-9:
            best = (total, levels, numbers, tuple(aside))
    assert best is not None
    return best


def _solve_once(carried: Carried, rows: Sequence[ClubRow]) -> tuple[Touchdowns, float]:
    st = carried.state
    total = 0.0
    s, off = 1.0, 0.0
    if len(carried.seeds) > 1:
        s, off, st.scale_on = _fit_rescaling(carried, rows)
    D_prior = {o: s * v + off for o, v in st.D.items()}
    st.D = dict(D_prior)
    step = 0.1 / st.league[0] if st.league and st.scale_on else 0.1
    known = [r for r in rows if r[0] in st.clubs and r[1] in st.D]

    def residual(r: ClubRow) -> float:
        c, o, td, h = r
        cl = st.clubs[c]
        return td - cl.a - cl.m * (D_prior[o] + HOME * h)

    if abs(s - 1.0) > 1e-5:
        # A level and the defence number its row faces split wrongly keep
        # their sum through the rows but not through the rescaling: the
        # residual it leaves, m e (s - 1), gives the split error e, kept where
        # the corrected level lands on tenths or on the rule.
        by_defence_all: dict[int, list[ClubRow]] = collections.defaultdict(list)
        for r in known:
            by_defence_all[r[1]].append(r)
        for o, orows in by_defence_all.items():
            r = orows[0]
            res = residual(r)
            if len(orows) != 1 or not EXPLAINED < abs(res) < 0.05:
                continue
            c = r[0]
            cl = st.clubs[c]
            if any(x[0] == c and x[1] != o for x in known):
                continue
            e = res / (cl.m * (s - 1.0))
            level = cl.a - cl.m * e
            if abs(e) < 1.0 and (
                _on_grid(level, 0.1, 1e-6) or abs(level - cl.a_rule()) < 1e-6
            ):
                cl.a = level
                D_prior[o] += s * e
                st.D[o] = D_prior[o]
    for group in _components([(c, o, td) for c, o, td, _ in known]):
        members = set(group)
        grows = [r for r in known if (r[0], r[1], r[2]) in members]
        nodes = len({r[0] for r in grows}) + len({r[1] for r in grows})
        if max(abs(residual(r)) for r in grows) < EXPLAINED:
            total += nodes
            continue
        by_club: dict[int, list[tuple[int, float, int]]] = collections.defaultdict(list)
        for c, o, td, h in grows:
            by_club[c].append((o, td, h))
        # A multiplier typed afresh, or a drive the public count misses, shows
        # in a club's own rows against carried numbers.
        for c, crow in by_club.items():
            if len(crow) >= 2 and any(
                abs(residual((c, o, td, h))) > EXPLAINED for o, td, h in crow
            ):
                refit = _refit_multiplier(st.clubs[c], crow, D_prior)
                if refit is not None:
                    _apply(st.clubs[c], refit)
        if max(abs(residual(r)) for r in grows) < EXPLAINED:
            total += nodes - 0.5
            continue
        # A club changed while a defence it faces stays pinned by another
        # club's explained row: that row alone reads its multiplier and level,
        # where a level change alone would leave the level off every grid.
        by_defence: dict[int, list[ClubRow]] = collections.defaultdict(list)
        for r in grows:
            by_defence[r[1]].append(r)
        for c, crow in by_club.items():
            cl = st.clubs[c]
            if all(abs(residual((c, o, td, h))) < EXPLAINED for o, td, h in crow):
                continue
            for o, td, h in crow:
                others = [r for r in by_defence[o] if r[0] != c]
                if not others or any(abs(residual(r)) > EXPLAINED for r in others):
                    continue
                shift = residual((c, o, td, h))
                level = cl.a + shift
                if (
                    abs(shift) < EXPLAINED
                    or _on_grid(level, 0.1, GRID)
                    or abs(level - cl.a_rule()) < EXPLAINED
                ):
                    break
                refit = _refit_one_row(cl, td, D_prior[o] + HOME * h)
                if refit is not None:
                    _apply(cl, refit)
                break
        if max(abs(residual(r)) for r in grows) < EXPLAINED:
            total += nodes - 0.5
            continue
        # A typed multiplier may return to the rule at a review, its opponents
        # written at once: try it on each drive table it may follow, one typed
        # club at a time.
        clubs = dict(st.clubs)
        rules = dict(carried.a_rule)
        found = _decompose(grows, clubs, D_prior, rules, step)
        best = (found, clubs, rules)
        for c in [c for c in by_club if st.clubs[c].m_typed and st.clubs[c].drives]:
            for drives in _multiplier_variants(st.clubs[c]):
                trial, trial_rules = dict(best[1]), dict(best[2])
                cl = replace(st.clubs[c], m_typed=False, drives=drives)
                cl.m = cl.m_rule()
                trial_rules[c] = cl.a_rule()
                if not _on_grid(cl.a, 0.1, TYPED):
                    cl.a = trial_rules[c]
                trial[c] = cl
                attempt = _decompose(grows, trial, D_prior, trial_rules, step)
                if attempt[0] > best[0][0] + 1e-9:
                    best = (attempt, trial, trial_rules)
        (sc, levels, numbers, _), clubs, _ = best
        st.clubs.update({c: clubs[c] for c in by_club})
        total += sc
        for c, level in levels.items():
            st.clubs[c].a = level
        st.D.update(numbers)
    return st, total


def _apply(club: Club, refit: Refit) -> None:
    m, a, drives, typed = refit
    club.m, club.a, club.m_typed = m, a, typed
    if drives is not None:
        club.drives = drives


type StateOf = Callable[[float, range], State | None]
"""The lines of some weeks live at a time, or nothing where the history has
none."""


def anchor_at(season: Season) -> float | None:
    """The last moment `LATER_WEEKS` later weeks remain: just before the first
    game of the week that many from the season's end is over."""
    week = season.last_week - LATER_WEEKS + 1
    if week not in season.kickoffs:
        return None
    return season.kickoffs[week][0] + OVER - BEFORE


@dataclass
class Chain:
    """What the chain keeps between calls: the moment it is anchored at, each
    link's touchdown inputs and ratings, and its latest link's whole read,
    from which the next link goes on."""

    anchored: float | None = None
    links: dict[float, Ratings] = field(default_factory=dict)
    latest: tuple[float, Touchdowns, Inversion] | None = None


def _ratings(found: Inversion) -> Ratings:
    return Ratings(units=found["units"], defs=found["defs"], kickers=found["kickers"])


class Linked:
    """The touchdown inputs carried from the anchor through each full pass
    since, a link at the moments just before and just after each, and the
    rest of the inputs read from the lines with them. A link is kept between
    calls only once it can no longer change: its pass can grow no further,
    and `games` holds every game the pass took in, a summary missing now
    perhaps there next call."""

    def __init__(
        self,
        season: Season,
        games: Mapping[int, Mapping[int, Game]],
        state_at: StateOf,
        passes: Sequence[Pass],
        kept: Chain,
    ) -> None:
        self.season = season
        self.games = games
        self.state_at = state_at
        self.passes = passes
        self.kept = kept
        self.anchor = anchor_at(season)
        if kept.anchored != self.anchor:
            kept.anchored, kept.links, kept.latest = self.anchor, {}, None
        # When the first game `games` lacks is over.
        self.whole_until = min(
            (
                kickoff + OVER
                for (club, week), (_, _, kickoff) in season.game.items()
                if week not in games.get(club, {})
            ),
            default=math.inf,
        )

    def _weeks(self, t: float) -> range:
        """The weeks after the one played at `t`."""
        played = max(
            (w for w, (first, _) in self.season.kickoffs.items() if first + OVER <= t),
            default=0,
        )
        return range(played + 1, self.season.last_week + 1)

    def _taken_at(self, t: float) -> float | None:
        """When the last full pass settled by `t` started: it took in every
        game over by then."""
        done = [p.start for p in self.passes if p.end + SETTLED <= t]
        return done[-1] if done else None

    def _start(self) -> tuple[float, Touchdowns, Inversion] | None:
        if self.kept.latest is not None or self.anchor is None:
            return self.kept.latest
        weeks = self._weeks(self.anchor)
        lines = self.state_at(self.anchor, weeks)
        found = None if lines is None else invert(self.season, lines, list(weeks))
        taken = self._taken_at(self.anchor)
        if found is None or taken is None:
            return None
        start = (self.anchor, anchored(found, sheet_of(self.games, taken)), found)
        if taken < self.whole_until:
            self.kept.latest = start
            self.kept.links[self.anchor] = _ratings(found)
        return start

    def _step(
        self, prev: tuple[Touchdowns, Inversion], t: float
    ) -> tuple[Touchdowns, Inversion] | None:
        weeks = self._weeks(t)
        lines = self.state_at(t, weeks)
        taken = self._taken_at(t)
        if lines is None or taken is None:
            return None
        state = solve(
            carry(prev[0], sheet_of(self.games, taken)),
            club_rows(clean_rows(self.season, lines, weeks)[0]),
        )
        touchdowns = TouchdownInputs(
            {c: club.a for c, club in state.clubs.items()},
            {c: club.m for c, club in state.clubs.items()},
            state.D,
        )
        found = invert(
            self.season, lines, list(weeks), touchdowns=touchdowns, previous=prev[1]
        )
        return None if found is None else (state, found)

    def inputs_at(self, t: float) -> Inversion | None:
        """The inputs at `t`: inverted from every later week before the
        anchor, and carried by the chain after it. A link whose lines cannot
        be read is passed over."""
        if self.anchor is None or t <= self.anchor:
            weeks = self._weeks(t)
            lines = self.state_at(t, weeks) if len(weeks) >= LATER_WEEKS else None
            return None if lines is None else invert(self.season, lines, list(weeks))
        start = self._start()
        if start is None:
            return None
        at, state, found = start
        if t < at:
            # Only links are kept from before the latest, and a link is never
            # asked for there except through `ratings_at`.
            return None
        keep = self.kept.latest is start
        bounds = sorted(
            (b, final)
            for p in self.passes
            if p.start > self.anchor and p.end + SETTLED <= t
            for b, final in (
                (p.start - BEFORE, True),
                (p.end + SETTLED, p.end + GAP <= t),
            )
            if at < b <= t
        )
        for b, final in bounds:
            link = self._step((state, found), b)
            if link is None:
                continue
            state, found = link
            at = b
            taken = self._taken_at(b)
            keep = keep and final and taken is not None and taken < self.whole_until
            if keep:
                self.kept.latest = (b, state, found)
                self.kept.links[b] = _ratings(found)
        if at == t:
            return found
        link = self._step((state, found), t)
        return None if link is None else link[1]

    def ratings_at(self, t: float) -> Ratings | None:
        if t in self.kept.links:
            return self.kept.links[t]
        found = self.inputs_at(t)
        return None if found is None else _ratings(found)
