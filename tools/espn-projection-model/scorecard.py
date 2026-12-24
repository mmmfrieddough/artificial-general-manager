"""Distribution and dependence checks shared by game forecasts and benchmarks."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import fmean

from fantasy_engine.nfl_model import defense, totals
from replay import crps

PASS = {
    0: "attempts",
    1: "completions",
    3: "pass_yards",
    4: "pass_td",
    20: "interceptions",
    64: "sacks_taken",
}
RUSH = {23: "carries", 24: "rush_yards", 25: "rush_td"}
RECEIVE = {58: "targets", 53: "catches", 42: "rec_yards", 43: "rec_td"}
KICK = {
    84: "fg_attempts",
    83: "fg_made",
    74: "long_fg",
    198: "fg_50s",
    201: "fg_60s",
    85: "fg_missed",
    87: "xp_attempts",
    86: "xp_made",
}
DEFENSE = {95: "picks", 96: "recoveries", 99: "sacks"}
STATS = {**PASS, **RUSH, **RECEIVE, 72: "lost", **KICK, **DEFENSE}
PLAYER = {
    "QB": PASS | RUSH,
    "RB": RUSH | RECEIVE,
    "WR1": RECEIVE,
    "WR2": RECEIVE,
    "TE": RECEIVE,
    "K": KICK,
    "DST": DEFENSE,
}
PPR = {
    3: 0.04,
    4: 4,
    20: -2,
    24: 0.1,
    25: 6,
    42: 0.1,
    43: 6,
    53: 1,
    72: -2,
    # A make of 60 or more counts in both, for the template's 6. ESPN's oldest
    # projections have no category for 50 to 59 alone.
    74: 5,
    201: 1,
    77: 4,
    80: 3,
    85: -1,
    86: 1,
    95: 2,
    96: 2,
    99: 1,
}
PRIMARY = {
    "QB": "pass_yards",
    "RB": "rush_yards",
    "WR1": "rec_yards",
    "WR2": "rec_yards",
    "TE": "rec_yards",
    "K": "fg_attempts",
    "DST": "sacks",
}


def ppr(line):
    return round(sum(v * PPR.get(k, 0) for k, v in line.items()), 10)


def validate(outcome, sides):
    """Reject broken samples before averaging or applying scoring rules."""
    if len(outcome.lines) != 2 or len(outcome.drives) != 2:
        raise ValueError("expected two teams")
    teams = []
    for lines, roster, n in zip(outcome.lines, sides, outcome.drives):
        if n < 0 or int(n) != n:
            raise ValueError("invalid drive count")
        dst = defense(roster)
        if lines.keys() - roster.keys() - {0} or dst not in lines:
            raise ValueError("wrong roster or missing defense")
        for pid, line in lines.items():
            if any(
                int(v) != v or (v < 0 and k not in (3, 24, 42, 127))
                for k, v in line.items()
            ):
                raise ValueError(f"invalid count for {pid}")
            if any(
                v
                and (stat in DEFENSE or stat in (94, 98, 100, 103, 104, 105, 120, 127))
                != (pid == dst)
                for stat, v in line.items()
            ):
                raise ValueError(f"misplaced defense credit for {pid}")
            if any(
                line[yards] and not line[count]
                for yards, count in ((3, 1), (24, 23), (42, 53))
            ):
                raise ValueError(f"yards without opportunities for {pid}")
            if not (
                line[0] >= line[1] + line[20]
                and line[1] >= line[4]
                and line[23] >= line[25]
                and line[58] >= line[53] >= line[43]
            ):
                raise ValueError(f"too few opportunities for {pid}")
            # ESPN groups makes, attempts, and misses by distance, then totals.
            # It also splits those of 50 or more at 60.
            if any(
                line[k] + line[k + 2] != line[k + 1] for k in (74, 77, 80, 86, 198, 201)
            ) or any(
                line[k] + line[k + 3] + line[k + 6] != line[k + 9]
                or line[k + 124] + line[k + 127] != line[k]
                for k in (74, 75, 76)
            ):
                raise ValueError(f"inconsistent kicking for {pid}")
        team = totals(lines)
        if team[58] > team[0] or (team[1], team[3], team[4]) != (
            team[53],
            team[42],
            team[43],
        ):
            raise ValueError("passing and receiving disagree")
        teams.append(team)
    for team, dst in zip(teams, reversed(teams)):
        if (team[20], team[64], team[72]) != (dst[95], dst[99], dst[96]):
            raise ValueError("offense and defense disagree")


def measures(lines, leaders, drives=None):
    """Key by side and role so that possession changes cannot swap players."""
    values = {}
    for side, team in enumerate(lines):
        t = totals(team)
        for k, name in STATS.items():
            values[side, "team." + name] = t[k]
        values[side, "team.plays"] = t[0] + t[23] + t[64]
        values[side, "team.td"] = t[4] + t[25]
        if drives is not None:
            values[side, "team.drives"] = drives[side]
    for side, role, pid in leaders:
        line = lines[side].get(pid, Counter())
        for k, name in PLAYER[role].items():
            values[side, role + "." + name] = line[k]
        values[side, role + ".ppr"] = ppr(line)
    return values


def gain(blocks):
    """Paired percent reduction in loss, with whole weeks left out in turn."""
    ref = sum(b[0] for b in blocks.values())
    loss = sum(b[1] for b in blocks.values())
    if not ref:
        return {}
    improvement = 100 * (1 - loss / ref)
    result = {"gain_pct": improvement}
    n = len(blocks)
    if n >= 3 and all(x < ref for x, _ in blocks.values()):
        loo = [100 * (1 - (loss - y) / (ref - x)) for x, y in blocks.values()]
        center = fmean(loo)
        width = 1.96 * math.sqrt((n - 1) / n * sum((x - center) ** 2 for x in loo))
        result["gain_interval"] = [improvement - width, improvement + width]
    return result


@dataclass
class Distribution:
    n: int = 0
    sums: Counter = field(default_factory=Counter)
    weeks: dict = field(default_factory=lambda: defaultdict(lambda: [0.0, 0.0]))

    def add(self, week, actual, draws, projection=None, reference=None):
        self.n += 1
        ordered = sorted(draws)
        n = len(ordered)
        mu = fmean(ordered)
        loss = crps(ordered, actual)
        zero = ordered.count(0) / n
        s = self.sums
        s["actual"] += actual
        s["mean"] += mu
        s["mse"] += (mu - actual) ** 2
        s["variance"] += sum((x - mu) ** 2 for x in draws) / (n - 1)
        s["crps"] += loss
        s["zero"] += zero
        s["actual_zero"] += actual == 0
        s["zero_brier"] += (zero - (actual == 0)) ** 2
        for size in (50, 90):
            tail = n * (100 - size) // 200
            low, high = ordered[tail], ordered[n - 1 - tail]
            s[f"coverage{size}"] += low <= actual <= high
            s[f"width{size}"] += high - low
        if projection is not None:
            s["scaled_mse"] += (actual - projection) ** 2
        if reference is not None:
            baseline = crps(reference, actual)
            s["reference_crps"] += baseline
            self.weeks[week][0] += baseline
        self.weeks[week][1] += loss

    def report(self):
        values = {k: v / self.n for k, v in self.sums.items()}
        for k in ("mse", "scaled_mse", "variance"):
            if k in values:
                values[
                    {"mse": "rmse", "scaled_mse": "scaled_rmse", "variance": "rms_sd"}[
                        k
                    ]
                ] = math.sqrt(values.pop(k))
        return {
            "n": self.n,
            **values,
            **gain(self.weeks),
            "weekly_crps_sum": {k: v[1] for k, v in self.weeks.items()},
        }


@dataclass
class Pair:
    n: int = 0
    x: float = 0
    y: float = 0
    xx: float = 0
    yy: float = 0
    xy: float = 0

    def add(self, x, y):
        self.n += 1
        self.x += x
        self.y += y
        self.xx += x * x
        self.yy += y * y
        self.xy += x * y

    def correlation(self):
        dx = self.xx - self.x**2 / self.n
        dy = self.yy - self.y**2 / self.n
        if min(dx, dy) <= 1e-10:
            return None
        return (self.xy - self.x * self.y / self.n) / math.sqrt(dx * dy)


def correlations(pairs, actual, draws):
    for kind in ("stat", "ppr"):
        columns = []
        for (side, key), xs in draws.items():
            role, stat = key.split(".")
            if role == "team" or stat != ("ppr" if kind == "ppr" else PRIMARY[role]):
                continue
            mu = fmean(xs)
            columns.append((side, role, actual[side, key] - mu, [x - mu for x in xs]))
        for i, (side, a, error, xs) in enumerate(columns):
            for other, b, residual, ys in columns[i + 1 :]:
                relation = "same" if side == other else "opposing"
                name = ".".join([kind, relation, *sorted([a, b])])
                observed, simulated = pairs[name]
                # Across teams, either role may be on the home side. Keep the
                # axes fixed even when their yardage scales differ.
                if a <= b:
                    observed.add(error, residual)
                    series = zip(xs, ys)
                else:
                    observed.add(residual, error)
                    series = zip(ys, xs)
                for x, y in series:
                    simulated.add(x, y)


def win(values):
    return fmean(1 if x > 0 else 0.5 if x == 0 else 0 for x in values)


@dataclass
class Wins:
    bins: dict = field(default_factory=lambda: defaultdict(Counter))
    weeks: dict = field(default_factory=lambda: defaultdict(lambda: [0.0, 0.0]))

    def add(self, week, prob, result, reference):
        bucket = self.bins[min(int(prob * 10), 9)]
        bucket["n"] += 1
        bucket["wins"] += result
        bucket["forecast"] += prob
        self.weeks[week][0] += (reference - result) ** 2
        self.weeks[week][1] += (prob - result) ** 2

    def report(self):
        n = sum(b["n"] for b in self.bins.values())
        return {
            "n": n,
            "brier": sum(b[1] for b in self.weeks.values()) / n,
            "reference_brier": sum(b[0] for b in self.weeks.values()) / n,
            **gain(self.weeks),
            "weekly_brier_sum": {k: v[1] for k, v in self.weeks.items()},
            "deciles": {
                i: {
                    "n": v["n"],
                    "forecast": v["forecast"] / v["n"],
                    "actual": v["wins"] / v["n"],
                }
                for i, v in self.bins.items()
            },
        }
