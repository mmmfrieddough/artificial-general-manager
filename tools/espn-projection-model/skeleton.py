"""Run seasons' stored weekly lines through the projection model's skeleton and
report, season by season, the share of lines each formula reproduces.

The skeleton is the 2026 formulas one stored week's lines can test: the typed
share grids, receivers summing to the passer, every floor counter, the bonus
polynomials and their ratios, the first-down regressions, the fumble block,
and the D/ST identities. The constants that can change before any season
(kicker distance shares and make-rate offsets, plays per TD, the 2-point
shares) are not tested here.

A stored line of a week every game of which had kicked off when the file was
fetched is that week's last projection before kickoff; only those weeks are
read. Projection lines carry no club since 2019, so each is placed on the club
of the player's result that week, or of his nearest week with a result."""

import argparse
import collections
import itertools
import math

import model
from model import DST, QB, RB, TE, WR, K

TOL_SHARE = 2e-5
"""How far, in percentage points, a listed share may sit from its grid."""


def ok(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(abs(a), abs(b)) or abs(a - b) < 1e-12


def rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-300)


def ok_print(served, computed, slack=0.0):
    """Equal within 1e-6, or served at three significant digits of computed,
    give or take slack."""
    if ok(served, computed):
        return True
    if served == 0:
        return False
    return (
        abs(served - computed)
        <= 0.6 * 10 ** (math.floor(math.log10(abs(served))) - 2) + slack
    )


def g(st, i):
    return st.get(i, 0.0)


def band_rows(mid, step):
    return {k: model.band_row(mid, step, k) for k in range(-15, 16)}


POINTS_ROWS = band_rows(model.P_MID, model.P_STEP)
YARDS_ROWS = band_rows(model.Y_MID, model.Y_STEP)


def nearest(vector, rows):
    best = min(rows, key=lambda k: max(abs(a - b) for a, b in zip(rows[k], vector)))
    return best, max(abs(a - b) for a, b in zip(rows[best], vector))


class Tally:
    """Per formula and season: lines, reproduced, reproduced with the feed's
    rounding accepted, the largest miss, a few misses, and counts by week."""

    def __init__(self):
        self.d = collections.defaultdict(
            lambda: {"n": 0, "k": 0, "kp": 0, "mx": 0.0, "ex": [], "absent": 0}
        )
        self.w = collections.defaultdict(lambda: [0, 0])
        self.week = 0

    def add(self, name, y, served, comp, tag, pr=False, tol=1e-6, slack=0.0):
        c = self.d[(name, y)]
        c["n"] += 1
        good = ok(served, comp, tol)
        e = rel(served, comp) if (served or comp) else 0.0
        if good:
            c["k"] += 1
        goodp = good or (pr and ok_print(served, comp, slack))
        self._week(name, y, goodp)
        if goodp:
            c["kp"] += 1
        else:
            c["mx"] = max(c["mx"], e)
            if len(c["ex"]) < 4:
                c["ex"].append((tag, served, comp))

    def flag(self, name, y, good, tag):
        c = self.d[(name, y)]
        c["n"] += 1
        c["k"] += bool(good)
        c["kp"] += bool(good)
        self._week(name, y, good)
        if not good and len(c["ex"]) < 4:
            c["ex"].append((tag,))

    def near(self, name, y, served, comp, tag, within):
        """Reproduced when served and computed differ by less than `within`."""
        c = self.d[(name, y)]
        c["n"] += 1
        good = abs(served - comp) < within
        c["k"] += good
        c["kp"] += good
        self._week(name, y, good)
        if not good:
            c["mx"] = max(c["mx"], abs(served - comp))
            if len(c["ex"]) < 4:
                c["ex"].append((tag, served, comp))

    def absent(self, name, y):
        self.d[(name, y)]["absent"] += 1

    def _week(self, name, y, good):
        cell = self.w[(name, y, self.week)]
        cell[0] += 1
        cell[1] += bool(good)


def played_weeks(season):
    """Weeks every game of which had kicked off when the file was fetched."""
    return {w for w, (first, last) in season.kickoffs.items() if last <= season.fetched}


def placed_lines(season):
    """(player id, week, position, club, points, stats) for every stored
    projection line with stats; club 0 where none could be found."""
    results = collections.defaultdict(dict)
    projected = []
    for pid, week, source, points, team, stats in season.rows:
        if not 1 <= week <= season.last_week:
            continue
        if source == 0 and team:
            results[pid][week] = team
        elif source == 1 and stats:
            parsed = {int(k): float(v) for k, v in stats.items()}
            projected.append((pid, week, points, parsed))
    lines = []
    for pid, week, points, stats in projected:
        if pid < model.DST_BASE:
            club = model.DST_BASE - pid
        elif week in results.get(pid, {}):
            club = results[pid][week]
        elif results.get(pid):
            near = min(results[pid], key=lambda w: (abs(w - week), w))
            club = results[pid][near]
        else:
            club = 0
        lines.append((pid, week, season.pos(pid), club, points, stats))
    return lines


def club_table(lines):
    """Each club-week with its screen status. clean: a passer, every
    listed target share a whole percent of the listed total, and receptions,
    receiving yards and receiving TDs summing to the passers'. half: the same
    on half percents. stale: clean once one or two receiver lines are set
    aside."""
    by_club = collections.defaultdict(list)
    for line in lines:
        if line[3]:
            by_club[(line[3], line[1])].append(line)
    out = {}
    for (club, week), ls in by_club.items():
        passers = [x for x in ls if g(x[5], 0) > 0]
        recv = [x for x in ls if g(x[5], 58) > 0]
        r = {
            "lines": ls,
            "passers": passers,
            "recv": recv,
            "status": "unclean",
            "aside": [],
        }
        out[(club, week)] = r
        if not passers or not recv:
            continue
        totals = [sum(g(x[5], i) for x in passers) for i in (1, 3, 4)]
        whole, half, sums = _screen(recv, *totals)
        r["whole"] = whole
        if whole and sums:
            r["status"] = "clean"
            continue
        if half and sums:
            r["status"] = "half"
            continue
        n = len(recv)
        drops = itertools.chain(
            itertools.combinations(range(n), 1), itertools.combinations(range(n), 2)
        )
        for drop in drops:
            if n - len(drop) < 3:
                continue
            rs = [x for i, x in enumerate(recv) if i not in drop]
            t = _screen(rs, *totals)
            if t and t[0] and t[2]:
                r.update(status="stale", aside=[recv[i] for i in drop], recv=rs)
                break
    return out


def _screen(rs, completions, yards, tds):
    """Whether the listed target shares sit on whole percents, on half
    percents, and whether the lines sum to the passers' totals."""
    total = sum(g(x[5], 58) for x in rs)
    if total <= 0:
        return None
    shares = [100 * g(x[5], 58) / total for x in rs]
    whole = all(abs(s - round(s)) <= TOL_SHARE for s in shares)
    half = all(abs(2 * s - round(2 * s)) <= 2 * TOL_SHARE for s in shares)
    sums = (
        ok(sum(g(x[5], 53) for x in rs), completions)
        and ok(sum(g(x[5], 42) for x in rs), yards)
        and ok(sum(g(x[5], 43) for x in rs), tds, 1e-5)
    )
    return whole, half, sums


def is_clean(r):
    return r["status"] in ("clean", "stale")


def _slack(ratio, x):
    """Half a unit in the third digit of x, carried through a ratio."""
    return ratio * 0.5 * 10 ** (math.floor(math.log10(abs(x))) - 2)


def line_checks(T, y, season, lines, played):
    for pid, wk, pos, club, pts, st in lines:
        if wk not in played:
            continue
        T.week = wk
        tag = f"{season.name(pid)} wk{wk}"
        if pos in (QB, RB, WR, TE):
            _passing(T, y, st, tag)
            _receiving(T, y, st, tag)
            _rushing(T, y, st, tag)
            _fumbles(T, y, st, tag)
            if 62 in st:
                T.add(
                    "L37 stat 62 = 19 + 26 + 44",
                    y,
                    st[62],
                    g(st, 19) + g(st, 26) + g(st, 44),
                    tag,
                    pr=True,
                )
            if g(st, 114) > 0:
                name = "L38 stats 116,117 = floor(kick return yds / 10,25)"
                T.add(name, y, g(st, 116), model.fl(st[114], 10), tag)
                T.add(name, y, g(st, 117), model.fl(st[114], 25), tag)
        elif pos == K and g(st, 84) > 0:
            _kicker(T, y, st, tag)
        elif pos == DST and g(st, 120) > 0:
            _dst(T, y, st, tag)


def _passing(T, y, st, tag):
    if g(st, 0) <= 0:
        return
    att, cmp_, yds, td = st[0], g(st, 1), g(st, 3), g(st, 4)
    T.add("L01 stat 2 = att - cmp", y, g(st, 2), att - cmp_, tag)
    T.add("L02 stat 21 = cmp / att", y, g(st, 21), cmp_ / att, tag)
    if g(st, 210) > 0:
        T.add("L03 stat 22 = pass yds / stat 210", y, g(st, 22), yds / st[210], tag)
    name = "L04 stats 5..10 = floor(pass yds / 5,10,20,25,50,100)"
    for i, dv in model.PASS_FLOORS:
        T.add(name, y, g(st, i), model.fl(yds, dv), tag)
    for i, dv in ((11, 5), (12, 10)):
        T.add(
            "L05 stats 11,12 = floor(cmp / 5,10)", y, g(st, i), model.fl(cmp_, dv), tag
        )
    if yds > 20:
        T.add(
            "L06 stat 17 = cubic(pass yds)",
            y,
            g(st, 17),
            model.poly(model.P17, yds),
            tag,
        )
        c0, c1, c2 = model.P15
        quadratic = c0 + c1 * yds + c2 * yds * yds
        T.add(
            "L08 stat 15 = quadratic(pass yds) with intercept",
            y,
            g(st, 15),
            quadratic,
            tag,
        )
        name = "L10 stat 211 = first downs from cmp, yds, TD (2023 regression)"
        if 211 in st:
            c = model.P211
            T.add(name, y, st[211], c[0] * cmp_ + c[1] * yds + c[2] * td + c[3], tag)
        else:
            T.absent(name, y)
    if g(st, 17) > 0:
        T.add(
            "L07 stat 18 = 119/881 x stat 17",
            y,
            g(st, 18),
            model.R18 * st[17],
            tag,
            pr=True,
        )
    if g(st, 15) > 0:
        T.add(
            "L09 stat 16 = 0.6535 x stat 15",
            y,
            g(st, 16),
            model.R_LONG * st[15],
            tag,
            pr=True,
        )


def _receiving(T, y, st, tag):
    if g(st, 58) <= 0:
        return
    rec, yds, td = g(st, 53), g(st, 42), g(st, 43)
    name = "L11 stats 47..51 = floor(rec yds / 5,10,20,25,50)"
    for i, dv in model.REC_FLOORS:
        T.add(name, y, g(st, i), model.fl(yds, dv), tag)
    if rec > 0:
        T.add("L13 stat 60 = rec yds / rec", y, g(st, 60), yds / rec, tag)
    if g(st, 210) > 0:
        T.add("L14 stat 61 = rec yds / stat 210", y, g(st, 61), yds / st[210], tag)
    if yds > 2:
        T.add(
            "L15 stat 56 = quartic(rec yds)",
            y,
            g(st, 56),
            model.poly(model.P56, yds),
            tag,
        )
        name = "L18 stat 213 = first downs from rec, yds, TD (2023 regression)"
        if 213 in st:
            c = model.P213
            T.add(name, y, st[213], c[0] * rec + c[1] * yds + c[2] * td + c[3], tag)
        else:
            T.absent(name, y)
    if g(st, 56) > 0:
        T.add(
            "L16 stat 57 = 3/97 x stat 56",
            y,
            g(st, 57),
            model.R57 * st[56],
            tag,
            pr=True,
            slack=_slack(model.R57, st[56]),
        )
    if g(st, 45) > 0:
        T.add(
            "L17 stat 46 = 0.6535 x stat 45",
            y,
            g(st, 46),
            model.R_LONG * st[45],
            tag,
            pr=True,
        )


def _rushing(T, y, st, tag):
    if g(st, 23) <= 0:
        return
    c, yds, td = st[23], g(st, 24), g(st, 25)
    name = "L19 stats 27..31 = floor(rush yds / 5,10,20,25,50)"
    for i, dv in model.RUSH_FLOORS:
        T.add(name, y, g(st, i), model.fl(yds, dv), tag)
    for i, dv in ((33, 5), (34, 10)):
        T.add(
            "L20 stats 33,34 = floor(carries / 5,10)", y, g(st, i), model.fl(c, dv), tag
        )
    T.add("L22 stat 39 = rush yds / carries", y, g(st, 39), yds / c, tag)
    if g(st, 210) > 0:
        T.add("L23 stat 40 = rush yds / stat 210", y, g(st, 40), yds / st[210], tag)
    T.add(
        "L24 stat 35 = quadratic(carries)",
        y,
        g(st, 35),
        model.poly(model.P35, c),
        tag,
        pr=True,
    )
    if g(st, 35) > 0:
        T.add(
            "L25 stat 36 = 0.7 x stat 35",
            y,
            g(st, 36),
            model.R36 * st[35],
            tag,
            pr=True,
            slack=_slack(model.R36, st[35]),
        )
    T.add(
        "L26 stat 37 = quadratic(rush yds)",
        y,
        g(st, 37),
        model.poly(model.P37, yds),
        tag,
        pr=True,
    )
    if g(st, 37) > 0:
        T.add(
            "L27 stat 38 = 33/967 x stat 37",
            y,
            g(st, 38),
            model.R38 * st[37],
            tag,
            pr=True,
            slack=_slack(model.R38, st[37]),
        )
    name = "L28 stat 212 = first downs from carries, yds, TD (2023 regression)"
    if 212 in st:
        p = model.P212
        T.add(name, y, st[212], p[0] + p[1] * c + p[2] * yds + p[3] * td, tag)
    else:
        T.absent(name, y)


def _fumbles(T, y, st, tag):
    kinds = []
    if g(st, 65) > 0 and g(st, 0) + g(st, 64) > 0:
        kinds.append(st[65] / (st[0] + g(st, 64)))
    if g(st, 66) > 0 and g(st, 23) > 0:
        kinds.append(st[66] / st[23])
    if g(st, 67) > 0 and g(st, 53) > 0:
        kinds.append(st[67] / st[53])
    if len(kinds) >= 2:
        name = "L29 one fumble rate per touch for all kinds on a line (65, 66, 67)"
        T.add(name, y, max(kinds), min(kinds), tag, tol=2e-5)
    if g(st, 65) > 0:
        T.add(
            "L30 stat 69 = 0.48 x stat 65 (sack fumbles lost)",
            y,
            g(st, 69),
            model.LOST[65] * st[65],
            tag,
            pr=True,
        )
    if g(st, 66) > 0:
        T.add(
            "L31 stat 70 = 0.46 x stat 66 (rush fumbles lost)",
            y,
            g(st, 70),
            model.LOST[66] * st[66],
            tag,
            pr=True,
            slack=_slack(model.LOST[66], st[66]),
        )
    if g(st, 67) > 0:
        T.add(
            "L32 stat 71 = 0.56 x stat 67 (receiving fumbles lost)",
            y,
            g(st, 71),
            model.LOST[67] * st[67],
            tag,
            pr=True,
        )
    if 68 in st:
        T.add(
            "L33 stat 68 = 65 + 66 + 67",
            y,
            st[68],
            g(st, 65) + g(st, 66) + g(st, 67),
            tag,
            pr=True,
        )
        T.add(
            "L36 stat 63 = 0.0044 x stat 68",
            y,
            g(st, 63),
            model.FUM_TD * st[68],
            tag,
            pr=True,
        )
    if 72 in st:
        T.add(
            "L34 stat 72 = 69 + 70 + 71",
            y,
            st[72],
            g(st, 69) + g(st, 70) + g(st, 71),
            tag,
            pr=True,
        )
        T.add(
            "L35 stat 73 = stat 72 + interceptions",
            y,
            g(st, 73),
            st[72] + g(st, 20),
            tag,
            pr=True,
        )


def _kicker(T, y, st, tag):
    name = "K05 missed = attempted - made (76, 79, 82, 85, 88)"
    for a, b, c in (
        (76, 75, 74),
        (79, 78, 77),
        (82, 81, 80),
        (85, 84, 83),
        (88, 87, 86),
    ):
        T.add(name, y, g(st, a), g(st, b) - g(st, c), tag, tol=1e-5)
    name = "K06 stat 83 = 74 + 77 + 80 and stat 84 = 75 + 78 + 81"
    T.add(name, y, g(st, 83), g(st, 74) + g(st, 77) + g(st, 80), tag)
    T.add(name, y, st[84], g(st, 75) + g(st, 78) + g(st, 81), tag)
    name = "K07 stats 198,199,200 = 74,75,76"
    if 198 in st:
        for a, b in ((198, 74), (199, 75), (200, 76)):
            T.add(name, y, g(st, a), g(st, b), tag)
    else:
        T.absent(name, y)
    name = (
        "K08 stat 214 = 54 x 74 + 45 x 77 + 30 x 80; 215 likewise on misses; 216 = sum"
    )
    if 214 in st:
        k54, k45, k30 = model.K_YARDS
        T.add(
            name, y, st[214], k54 * g(st, 74) + k45 * g(st, 77) + k30 * g(st, 80), tag
        )
        T.add(
            name,
            y,
            g(st, 215),
            k54 * g(st, 76) + k45 * g(st, 79) + k30 * g(st, 82),
            tag,
        )
        T.add(name, y, g(st, 216), st[214] + g(st, 215), tag)
    else:
        T.absent(name, y)


def _dst(T, y, st, tag):
    T.add("D01 stat 100 = 2 x stat 99", y, g(st, 100), 2 * g(st, 99), tag)
    if g(st, 106) > 0:
        T.add(
            "D02 stat 96 = 0.65 x stat 106",
            y,
            g(st, 96),
            model.FR_PER_FF * st[106],
            tag,
        )
    T.add(
        "D03 stat 94 = 103 + 104", y, g(st, 94), g(st, 103) + g(st, 104), tag, tol=1e-5
    )
    returns = g(st, 93) + g(st, 101) + g(st, 102) + g(st, 103) + g(st, 104)
    T.add(
        "D04 stat 105 = 93 + 101 + 102 + 103 + 104",
        y,
        g(st, 105),
        returns,
        tag,
        tol=1e-5,
    )
    name = "D05 stats 110,111 = floor(tackles / 3,5)"
    if 109 in st:
        T.add(name, y, g(st, 110), model.fl(st[109], 3), tag)
        T.add(name, y, g(st, 111), model.fl(st[109], 5), tag)
    else:
        T.absent(name, y)
    name = "D06 stat 126 = stat 120 and stat 137 = stat 127"
    T.add(name, y, g(st, 126), st[120], tag)
    T.add(name, y, g(st, 137), g(st, 127), tag)
    points = [g(st, b) for b in model.PB]
    yards = [g(st, b) for b in model.YB]
    T.flag(
        "D07 points-allowed bands are one of the 31 table rows (5e-9)",
        y,
        nearest(points, POINTS_ROWS)[1] < 5e-9,
        tag,
    )
    T.flag(
        "D08 yards-allowed bands are one of the 31 table rows (5e-9)",
        y,
        nearest(yards, YARDS_ROWS)[1] < 5e-9,
        tag,
    )


def club_checks(T, y, season, lines, played):
    kick = collections.defaultdict(list)
    dst = {}
    for line in lines:
        if line[2] == K and g(line[5], 84) > 0 and line[3]:
            kick[(line[3], line[1])].append(line)
        if line[2] == DST and g(line[5], 120) > 0:
            dst[(line[3], line[1])] = line
    # The band rank rule, among the D/ST lines of clubs with a game that week.
    for wk in sorted(played):
        T.week = wk
        week_lines = [
            (c, x[5]) for (c, w), x in dst.items() if w == wk and (c, wk) in season.game
        ]
        for name, bands, rows, key in (
            (
                "D09 points bands row = rank of stat 120 that week (k = p-16 or p-17)",
                model.PB,
                POINTS_ROWS,
                120,
            ),
            (
                "D10 yards bands row = rank of stat 127 that week",
                model.YB,
                YARDS_ROWS,
                127,
            ),
        ):
            order = sorted(week_lines, key=lambda x: -x[1].get(key, 0))
            for i, (c, s) in enumerate(order):
                k, e = nearest([g(s, b) for b in bands], rows)
                if e > 5e-9:
                    continue
                row = model.rank_row(i + 1)
                T.flag(name, y, k == row, f"{season.abbrev.get(c, c)} wk{wk}")
    table = club_table(lines)
    for (club, wk), r in table.items():
        if wk not in played:
            continue
        T.week = wk
        tag = f"{season.abbrev.get(club, club)} wk{wk}"
        if r["passers"]:
            T.flag("C00 one passer line per club-week", y, len(r["passers"]) == 1, tag)
        if not r["passers"] or not r["recv"]:
            continue

        def q(i, r=r):
            return sum(g(x[5], i) for x in r["passers"])

        rc = r["recv"] if is_clean(r) else [x for x in r["lines"] if g(x[5], 58) > 0]
        total = sum(g(x[5], 58) for x in rc)
        for x in rc:
            s = 100 * x[5][58] / total
            if s >= 1.5:
                name = "C01 listed target share (1.5%+) is a whole percent of the listed total, per line"
                T.flag(name, y, abs(s - round(s)) <= TOL_SHARE, tag)
        name = (
            "C02 whole club table: every listed share a whole percent, summing to 100"
        )
        T.flag(name, y, r.get("whole", False) or is_clean(r), tag)
        T.add(
            "C03 receptions sum to the passers' completions",
            y,
            sum(g(x[5], 53) for x in rc),
            q(1),
            tag,
        )
        T.add(
            "C04 receiving yards sum to the passers' yards",
            y,
            sum(g(x[5], 42) for x in rc),
            q(3),
            tag,
        )
        T.add(
            "C05 receiving TDs sum to the passers' TDs",
            y,
            sum(g(x[5], 43) for x in rc),
            q(4),
            tag,
            tol=1e-5,
        )
        if not (is_clean(r) or r["status"] == "half"):
            continue
        # From here on, club-weeks whose identities hold.
        kept = [x for x in r["lines"] if x not in r["aside"]]
        pass_td = q(4)
        td = pass_td + sum(g(x[5], 25) for x in kept)
        # Carry shares: the non-passers are shares of a base; look for the
        # passers' designed share that puts them all on half percents.
        nonqb = [x for x in kept if g(x[5], 23) > 0 and g(x[5], 0) <= 0]
        if len(nonqb) >= 3:
            carries = sum(x[5][23] for x in nonqb)
            found = any(
                all(
                    abs(2 * s - round(2 * s)) <= 2e-4
                    for s in ((100 - q2 / 2) * x[5][23] / carries for x in nonqb)
                )
                for q2 in range(61)
            )
            name = "C06 carry shares on the half-percent grid for some whole or half designed share of the passers"
            T.flag(name, y, found, tag)
        p2 = q(19)
        r2 = sum(g(x[5], 26) for x in kept)
        if p2 > 0 and pass_td > 0:
            ratio = p2 / pass_td
            for x in rc:
                if g(x[5], 43) > 0.02 and g(x[5], 44) > 0:
                    name = "C10 stat 44 = receiving TD x (club stat 19 / club pass TD)"
                    T.add(name, y, x[5][44], x[5][43] * ratio, tag, pr=True, tol=2e-5)
        if (club, wk) not in season.game:
            continue
        opp = dst.get((season.game[(club, wk)][0], wk))
        if opp is None:
            continue
        o = opp[5]
        T.add(
            "D11 opposing D/ST sacks (99) = passers' stat 64", y, g(o, 99), q(64), tag
        )
        T.add(
            "D12 opposing D/ST interceptions (95) = passers' stat 20",
            y,
            g(o, 95),
            q(20),
            tag,
        )
        rush = sum(g(x[5], 24) for x in kept)
        allowed = q(3) + rush - model.SACK_YARDS * q(64)
        T.add(
            "D13 yards allowed (127) = pass yds + rush yds - 6.5 x sacks",
            y,
            g(o, 127),
            allowed,
            tag,
        )
        ks = kick.get((club, wk), [])
        own = dst.get((club, wk))
        if len(ks) == 1 and own is not None:
            kicker = ks[0][5]
            returns = g(own[5], 101) + g(own[5], 102)
            points = (
                6 * (td + returns) + 3 * g(kicker, 83) + g(kicker, 86) + 2 * (p2 + r2)
            )
            name = "D14 points allowed (120) = 6 x (TDs + return TDs) + 3 FG + XP + 2 x 2-pt (within 2e-4 points)"
            T.near(name, y, g(o, 120), points, tag, 2e-4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seasons", nargs="+", help="season files fetch.py writes")
    args = parser.parse_args()
    T = Tally()
    years = []
    for path in args.seasons:
        season = model.Season(path)
        played = played_weeks(season)
        lines = placed_lines(season)
        years.append(season.year)
        line_checks(T, season.year, season, lines, played)
        club_checks(T, season.year, season, lines, played)
        unplaced = sum(1 for x in lines if not x[3] and x[1] in played)
        stored = sum(1 for x in lines if x[1] in played)
        print(
            f"{season.year}: weeks {_ranges(played)}, fetched"
            f" {model.est(season.fetched)}, {stored} stored lines,"
            f" {unplaced} without a club"
        )
    names = sorted({name for name, y in T.d})
    print()
    print(
        "Share of stored lines (or club-weeks) reproduced within 1e-6 relative, in percent."
        ' "(p)" adds a second figure where accepting the feed\'s three-digit rounding'
        ' changes it; "abs" means the stat is not served that season.'
    )
    print(f"{'formula':<100}" + "".join(f"{y:8d}" for y in years))
    for name in names:
        cells, cellsp, differs = [], [], False
        for y in years:
            c = T.d.get((name, y))
            if not c or (c["n"] == 0 and c["absent"] == 0):
                cells.append("       .")
                cellsp.append("       .")
            elif c["n"] == 0:
                cells.append("     abs")
                cellsp.append("     abs")
            else:
                cells.append(f"{100 * c['k'] / c['n']:8.1f}")
                cellsp.append(f"{100 * c['kp'] / c['n']:8.1f}")
                differs |= c["kp"] != c["k"]
        print(f"{name[:100]:<100}" + "".join(cells))
        if differs:
            label = "      (p) with three-digit rounding accepted"
            print(f"{label:<100}" + "".join(cellsp))
    print()
    print(
        "By week, for every season and formula between 2% and 98% (rounding accepted)"
    )
    print(f"{'formula':<52} {'year':>4}  " + " ".join(f"{w:4d}" for w in range(1, 19)))
    for name in names:
        for y in years:
            c = T.d.get((name, y))
            if not c or c["n"] < 20 or not 0.02 < c["kp"] / c["n"] < 0.98:
                continue
            weeks = []
            for w in range(1, 19):
                n, good = T.w.get((name, y, w), (0, 0))
                weeks.append(f"{100 * good / n:4.0f}" if n else "   .")
            print(f"{name[:52]:<52} {y:4d}  " + " ".join(weeks))
    print()
    print("Lines or club-weeks tested, and the largest miss with an example")
    for name in names:
        for y in years:
            c = T.d.get((name, y))
            if not c or not c["n"]:
                continue
            example = ""
            if c["ex"]:
                parts = (
                    f"{v:.6g}" if isinstance(v, float) else str(v) for v in c["ex"][0]
                )
                example = f"  [{', '.join(parts)}]"
            misses = c["n"] - c["kp"]
            print(
                f"{name[:60]:<60} {y:4d}  n {c['n']:6d}  misses {misses:5d}"
                f"  largest {c['mx']:.1e}{example}"
            )


def _ranges(weeks):
    runs = []
    for w in sorted(weeks):
        if runs and w == runs[-1][1] + 1:
            runs[-1][1] = w
        else:
            runs.append([w, w])
    return ", ".join(str(a) if a == b else f"{a} to {b}" for a, b in runs)


if __name__ == "__main__":
    main()
