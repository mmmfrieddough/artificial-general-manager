"""Measure dependence between weekly ESPN errors and audit box-score totals."""

import argparse
import itertools
import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass

from model import DST, DST_BASE, PA_PTS, QB, RB, TE, WR, YA_PTS, K, Season

POSITIONS = {QB: "QB", RB: "RB", WR: "WR", TE: "TE", K: "K", DST: "DST"}


@dataclass
class Line:
    pid: int
    club: int
    position: int
    points: float
    stats: dict[int, float]


def weekly(season):
    """Use the result for club membership, even on a recorded inactive week."""
    projections = defaultdict(list)
    results = defaultdict(dict)
    for pid, week, source, points, team, stats in season.rows:
        if not 1 <= week <= season.last_week or (season.year == 2026 and week > 14):
            continue
        # Most projections that week contain only a placeholder for games played (210).
        if (season.year, week) == (2023, 1):
            continue
        line = Line(
            pid, team, season.pos(pid), points, {int(k): v for k, v in stats.items()}
        )
        # A trade can leave an extra empty result on the old club.
        if source == 0 and team and (line.stats or pid not in results[week]):
            results[week][pid] = line
        if source == 1 and line.stats.keys() - {210}:
            projections[week].append(line)

    for week, lines in sorted(projections.items()):
        if season.kickoffs[week][1] > season.fetched:
            raise ValueError(f"{season.year} week {week} still in progress or ahead")
        actual = results[week]
        # Buffalo at Cincinnati was cancelled.
        excluded = (2, 4) if (season.year, week) == (2022, 17) else ()
        opponents = {
            club: game[0]
            for (club, w), game in season.game.items()
            if w == week and club not in excluded
        }
        for p in lines:
            if p.position == DST:
                p.club = DST_BASE - p.pid
            elif p.pid in actual:
                p.club = actual[p.pid].club
        if excluded:
            lines = [p for p in lines if p.club not in excluded]
        yield lines, actual, opponents


def components(p, a):
    """Split the standardized error, leaving all remaining credits in other."""

    def diff(k):
        return a.stats.get(k, 0) - p.stats.get(k, 0)

    if p.position == DST:
        parts = {
            "points_allowed": sum(v * diff(k) for k, v in PA_PTS.items()),
            "yards_allowed": sum(v * diff(k) for k, v in YA_PTS.items()),
            "takeaways": 2 * (diff(95) + diff(96)),
            "sacks": diff(99),
            "td": 6 * diff(105),
        }
    elif p.position == K:
        parts = {
            "fg": 5 * diff(74) + 4 * diff(77) + 3 * diff(80) - diff(85),
            "xp": diff(86),
        }
    else:
        parts = {
            "yards": 0.04 * diff(3) + 0.1 * (diff(24) + diff(42)),
            "td": 4 * diff(4) + 6 * (diff(25) + diff(43)),
            "catches": diff(53),
            "losses": -2 * (diff(20) + diff(72)),
        }
    parts["other"] = a.points - p.points - sum(parts.values())
    # A fixed spread multiplier per position cancels in each pair's correlation.
    return {name: v / math.sqrt(max(5, p.points)) for name, v in parts.items()}


def pairs(projected, actual, opponents):
    pools = defaultdict(list)
    for p in projected:
        a = actual.get(p.pid)
        # The team result can appear on inactive rows. Stat 210 marks an appearance.
        if (
            a
            and a.stats.keys() - {155, 156, 157}
            and p.club in opponents
            and p.points > 0
            and p.position in POSITIONS
        ):
            pools[p.position].append(p)
    games = defaultdict(list)
    for pos, lines in sorted(pools.items()):
        for p in sorted(lines, key=lambda p: (-p.points, p.pid))[
            : 40 if pos in (RB, WR) else 16
        ]:
            games[min(p.club, opponents[p.club])].append(
                (p, components(p, actual[p.pid]))
            )
    for game in games.values():
        for (p, a), (q, b) in itertools.combinations(game, 2):
            branch = "same" if p.club == q.club else "opp"
            yield (
                (branch, POSITIONS[p.position], POSITIONS[q.position]),
                a,
                b,
            )


def shares(projected, actual, position, stat):
    """Decompose opportunities into a fixed-share volume change and reallocation."""

    def count(p):
        return p.stats.get(stat, 0)

    expected = sum(map(count, projected))
    observed = sum(map(count, actual.values()))
    leaders = sorted(
        (p for p in projected if p.position == position and count(p) > 0),
        key=lambda p: (-count(p), p.pid),
    )[:2]
    if len(leaders) == 2 and all(p.pid in actual for p in leaders):
        for p in leaders:
            fixed = count(p) / expected * observed
            yield {"volume": fixed - count(p), "share": count(actual[p.pid]) - fixed}


def estimate(weeks):
    """Jackknife whole weeks because pairs can share players and games."""

    a, b = zip(*itertools.chain.from_iterable(weeks))
    x = [sum(v.values()) for v in a]
    y = [sum(v.values()) for v in b]
    r = statistics.correlation(x, y)
    leave = []
    start = 0
    for block in weeks:
        stop = start + len(block)
        leave.append(statistics.correlation(x[:start] + x[stop:], y[:start] + y[stop:]))
        start = stop
    se = statistics.pstdev(leave) * math.sqrt(len(leave) - 1)
    denom = statistics.stdev(x) * statistics.stdev(y)
    parts = {}
    for i in a[0]:
        for j in b[0]:
            parts[i, j] = (
                statistics.covariance([v[i] for v in a], [v[j] for v in b]) / denom
            )
    assert math.isclose(sum(parts.values()), r, abs_tol=1e-10)
    return len(a), r, se, parts


# Each row is a pair of measurements of the same count or yardage.
CHECKS = {
    "catches": (1, 53),
    "yards": (3, 42),
    "td": (4, 43),
    "picks": (20, 95),
    "sacks": (64, 99),
}


def differences(players, defense):
    for name, (left, right) in CHECKS.items():
        other = defense if right in (95, 99) else players
        x = sum(p.stats.get(left, 0) for p in players)
        y = sum(p.stats.get(right, 0) for p in other)
        yield name, abs(x - y)


def audit(seasons):
    samples = defaultdict(list)
    gaps = defaultdict(Counter)
    counts = Counter()
    for season in seasons:
        for lines, actual, opponents in weekly(season):
            counts["weeks"] += 1
            groups = defaultdict(list)
            for key, a, b in pairs(lines, actual, opponents):
                groups[key].append((a, b))
            projected = defaultdict(list)
            observed = defaultdict(dict)
            placed = True
            for p in lines:
                if p.club not in opponents:
                    placed = False
                    counts["unplaced"] += 1
                projected[p.club].append(p)
            for p in actual.values():
                observed[p.club][p.pid] = p
            for team, opp in opponents.items():
                players = projected[team]
                for label, pos, k in (("targets", WR, 58), ("carries", RB, 23)):
                    pair = list(shares(players, observed[team], pos, k))
                    if pair:
                        groups["shares", label, POSITIONS[pos]].append(pair)
                defense = [p for p in projected[opp] if p.position == DST]
                if not any(p.stats.get(0) for p in players) or not defense:
                    counts["incomplete"] += 1
                    continue
                counts["offenses"] += 1
                counts["fully placed"] += int(placed)
                counts["negative receiving TD"] += sum(
                    p.stats.get(43, 0) < 0 for p in players
                )
                result = dict(
                    differences(
                        observed[team].values(),
                        [p for p in observed[opp].values() if p.position == DST],
                    )
                )
                for name, gap in differences(players, defense):
                    gaps[name]["over 0.01"] += gap > 0.01
                    gaps[name]["over 0.1"] += gap > 0.1
                    gaps[name]["over 0.1 fully placed"] += placed and gap > 0.1
                    gaps[name]["result unequal"] += result[name] > 0
            for key, rows in groups.items():
                samples[key].append(rows)
    print(dict(counts))
    for name, values in gaps.items():
        print(name, dict(values))
    for key, rows in sorted(samples.items()):
        if len(rows) < 3 or sum(map(len, rows)) < 200:
            continue
        n, r, se, parts = estimate(rows)
        print(
            *key,
            n,
            f"{r:+.3f} SE {se:.3f}",
            *(
                f"{i}/{j} {v:+.3f}"
                for (i, j), v in sorted(parts.items(), key=lambda p: -abs(p[1]))
                if abs(v) >= 0.015
            ),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", help="season files written by fetch.py")
    audit(Season(path) for path in parser.parse_args().files)
