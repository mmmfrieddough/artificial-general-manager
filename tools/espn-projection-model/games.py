"""Measure within-game errors on ESPN's PPR template, split after 2021."""

import argparse
import csv
import gzip
import math
import statistics as stats
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from operator import itemgetter
from pathlib import Path

from model import DST, PA_PTS, QB, RB, TE, WR, YA_PTS, K, Season
from skeleton import placed_lines

POSITIONS = {QB: "QB", RB: "RB", WR: "WR", TE: "TE", K: "K", DST: "D/ST"}


def nflverse_clubs(season):
    clubs = {}
    for club, name in season.abbrev.items():
        name = name.upper()
        clubs[{"WSH": "WAS", "LAR": "LA", "OAK": "LV"}.get(name, name)] = club
    return clubs


def drives(path, season):
    """Count each nflverse fixed drive once, for its first named possession."""
    clubs = nflverse_clubs(season)
    counts = Counter()
    seen = set()
    with gzip.open(path, "rt", newline="") as file:
        rows = csv.reader(file)
        columns = next(rows)
        fields = ("season_type", "week", "game_id", "fixed_drive", "posteam")
        extract = itemgetter(*(columns.index(k) for k in fields))
        for row in rows:
            kind, week, game, drive, team = extract(row)
            if kind != "REG" or not drive or not team or (game, drive) in seen:
                continue
            seen.add((game, drive))
            counts[clubs[team], int(week)] += 1
    return counts


def included(year, week, club):
    # Missing projections and the abandoned Buffalo at Cincinnati game.
    return (year, week) != (2023, 1) and not (
        (year, week) == (2022, 17) and club in (2, 4)
    )


@dataclass
class Player:
    pid: int
    position: int
    club: int
    projection: float
    error: float
    projected: Counter
    actual: Counter

    @property
    def scale(self):
        return math.sqrt(max(self.projection, 5))

    def parts(self):
        """Split the PPR projection error by scoring term."""
        delta = self.actual.copy()
        delta.subtract(self.projected)
        if self.position == WR:
            terms = {
                "catches": delta[53],
                "yards": delta[42] / 10,
                "TD": 6 * delta[43],
            }
        elif self.position == DST:
            terms = {
                "points": sum(v * delta[k] for k, v in PA_PTS.items()),
                "yards": sum(v * delta[k] for k, v in YA_PTS.items()),
                "sacks": delta[99],
                "INT": 2 * delta[95],
                "recoveries": 2 * delta[96],
                "TD": 6 * delta[105],
            }
        elif self.position == K:
            terms = {
                "FG": 5 * delta[74] + 4 * delta[77] + 3 * delta[80] - delta[85],
                "XP": delta[86],
            }
        else:
            raise ValueError(self.position)
        terms["other"] = self.error - sum(terms.values())
        return terms


def pairs(players, opponents):
    """Rank within position before forming unordered pairs in the same game."""
    selected = []
    for pos in POSITIONS:
        limit = 40 if pos in (RB, WR) else 16
        pool = (p for p in players if p.position == pos)
        selected.extend(sorted(pool, key=lambda p: (-p.projection, p.pid))[:limit])
    for a, b in combinations(selected, 2):
        if a.club == b.club or opponents[a.club] == b.club:
            yield (a.position, b.position, a.club == b.club), (a, b)


def estimate(rows):
    x, y = zip(*rows)
    return stats.correlation(x, y)


def interval(weeks):
    """Delete one whole week at a time so pairs sharing players stay together."""
    rows = [pair for group in weeks.values() for pair in group]
    r = estimate(rows)
    leave_out = [
        estimate([p for w, group in weeks.items() if w != omit for p in group])
        for omit in weeks
    ]
    se = math.sqrt(len(weeks) - 1) * stats.pstdev(leave_out)
    return len(rows), r, se


def contributions(sample):
    """Use the full errors' standard deviations so the parts sum to Pearson's r."""
    x = [a.error / a.scale for a, b in sample]
    y = [b.error / b.scale for a, b in sample]
    denom = stats.stdev(x) * stats.stdev(y)
    parts = defaultdict(list)
    for _, b in sample:
        for key, value in b.parts().items():
            parts[key].append(value / b.scale)
    return {k: stats.covariance(x, v) / denom for k, v in parts.items()}


def totals(lines):
    result = Counter()
    for line in lines.values():
        result.update(line)
    return result


def box(team):
    return {
        "plays": team[0] + team[23] + team[64],
        "attempts": team[0],
        "carries": team[23],
        "pass yards": team[3],
        "rush yards": team[24],
        "pass TD": team[4],
        "rush TD": team[25],
        "TD": team[4] + team[25],
        "FG": team[83],
        "XP": team[86],
        "INT": team[20],
        "lost": team[72],
        "sacks": team[64],
    }


def balance(team, defense):
    return {
        "completions": team[1] - team[53],
        "pass yards": team[3] - team[42],
        "pass TD": team[4] - team[43],
        "INT": team[20] - defense[95],
        "sacks": team[64] - defense[99],
        "lost": team[72] - defense[96],
        # Estimate net passing yards by allowing 6.5 yards lost per sack.
        "yards allowed": team[3] + team[24] - 6.5 * team[64] - defense[127],
    }


def shares(lines, actual, stat):
    """Observed squared allocation error vs independent assignment of each touch."""
    forecast = sum(line[stat] for line in lines.values())
    count = sum(line[stat] for line in actual.values())
    if not forecast or not count:
        return Counter()
    result = Counter(count=count, clubs=1)
    for pid in lines.keys() | actual.keys():
        share = lines[pid][stat] / forecast if pid in lines else 0
        got = actual[pid][stat] if pid in actual else 0
        result["squared"] += (got - count * share) ** 2
        result["binomial"] += count * share * (1 - share)
        if not share:
            result["unlisted"] += got
    return result


class Study:
    def __init__(self):
        self.samples = defaultdict(lambda: defaultdict(list))
        self.games = []
        self.excluded = []
        self.all_passers = []
        self.gaps = defaultdict(list)
        self.touches = defaultdict(Counter)
        self.negatives = []
        self.appeared = 0
        self.fumbles = []
        self.tiers = Counter()
        self.negative_residuals = 0

    def season(self, season, counts):
        year = season.year
        results = {}
        actual = defaultdict(dict)
        projected = defaultdict(dict)
        defense = {}
        pools = defaultdict(list)
        for pid, week, source, points, club, raw in season.rows:
            if source != 0 or not included(year, week, club):
                continue
            line = Counter({int(k): v for k, v in raw.items()})
            if season.pos(pid) != DST:
                actual[club, week][pid] = line
            # A games-played flag (210) counts even for a scoreless appearance.
            if line.keys() - {155, 156, 157, 210} or line[210]:
                results[pid, week] = (club, points, line)

        for pid, week, pos, club, points, raw in placed_lines(season):
            if not (raw.keys() - {210}) or not included(year, week, club):
                continue
            line = Counter(raw)
            if pos == DST:
                defense[club, week] = line
                minimum = sum(
                    line[k] * floor
                    for k, floor in zip(PA_PTS, (0, 1, 7, 14, 18, 22, 28, 35, 46))
                )
                self.tiers["lines"] += 1
                if minimum > line[120] + 0.01:
                    self.tiers["infeasible"] += 1
            else:
                projected[club, week][pid] = line
                if line[43] < 0:
                    self.negatives.append((year, week, pid, line[43]))
            if pos in POSITIONS and (pid, week) in results:
                team, score, played = results[pid, week]
                pools[week].append(
                    Player(pid, pos, team, points, score - points, line, played)
                )

        for lines in projected.values():
            if abs(sum(line[4] - line[43] for line in lines.values())) < 1e-6:
                self.negative_residuals += sum(line[43] < 0 for line in lines.values())

        for week, pool in pools.items():
            opponents = {p.club: season.game[p.club, week][0] for p in pool}
            self.appeared += len(pool)
            for key, pair in pairs(pool, opponents):
                self.samples[key][year, week].append(pair)

            # Check how sensitive the QB and D/ST correlation is to the weekly cut.
            defenses = {p.club: p for p in pool if p.position == DST}
            passers = {}
            for p in pool:
                if p.position == QB and (
                    p.club not in passers or p.projection > passers[p.club].projection
                ):
                    passers[p.club] = p
            for club, qb in passers.items():
                dst = defenses.get(opponents[club])
                if dst:
                    self.all_passers.append(
                        (qb.error / qb.scale, dst.error / dst.scale)
                    )

        def side(team, facing, week, expected):
            key = team, week
            lines = projected[key]
            played = actual[key]
            result = totals(played)
            if not result[0] or not counts[key]:
                raise ValueError((year, week, team, "missing results"))
            self.fumbles.append((expected[72], defense[facing, week][96], result[72]))
            for name, gap in balance(expected, defense[facing, week]).items():
                self.gaps[name].append(gap)
            for stat in (58, 23):
                allocation = shares(lines, played, stat)
                self.touches[stat, "all"].update(allocation)
                if not allocation["unlisted"]:
                    self.touches[stat, "all opportunities projected"].update(allocation)
            p = box(expected)
            return {
                "drives": counts[key],
                **{k: v - p[k] for k, v in box(result).items()},
            }

        for (club, week), (opp, home, _) in season.game.items():
            if home == 1 and included(year, week, club):
                home_stats = totals(projected[club, week])
                away_stats = totals(projected[opp, week])
                if not all(t[0] and t[84] for t in (home_stats, away_stats)):
                    self.excluded.append((year, week, club, opp))
                    continue
                self.games.append(
                    (
                        side(club, opp, week, home_stats),
                        side(opp, club, week, away_stats),
                    )
                )

    def report(self):
        print("Appearances", self.appeared, "games", len(self.games))
        print("Excluded from club analysis", self.excluded)
        print(
            "All first QB vs opposing defense",
            len(self.all_passers),
            estimate(self.all_passers),
        )
        for key, weeks in sorted(self.samples.items()):
            a, b, same = key
            sample = [p for group in weeks.values() for p in group]
            if len(sample) < 200:
                continue
            grouped = {
                w: [(x.error / x.scale, y.error / y.scale) for x, y in group]
                for w, group in weeks.items()
            }
            n, r, se = interval(grouped)
            print(
                POSITIONS[a],
                POSITIONS[b],
                "same" if same else "opp",
                n,
                f"{r:+.4f} ({r - 1.96 * se:+.3f}, {r + 1.96 * se:+.3f}) SE {se:.4f}",
            )
            if key in (
                (QB, WR, True),
                (QB, DST, False),
                (K, DST, False),
                (QB, K, True),
            ):
                parts = contributions(sample)
                print("  ", {k: round(v, 4) for k, v in parts.items()})
                x, y = zip(*[(p.error, q.error) for p, q in sample])
                print(
                    "   SD independent, sum, margin",
                    *[
                        round(v, 2)
                        for v in (
                            math.hypot(stats.stdev(x), stats.stdev(y)),
                            stats.stdev(u + v for u, v in zip(x, y)),
                            stats.stdev(u - v for u, v in zip(x, y)),
                        )
                    ],
                )
        print("Club: mean, SD, deciles, home-away r")
        for key in self.games[0][0]:
            values = [side[key] for game in self.games for side in game]
            cuts = stats.quantiles(values, n=10)
            across = estimate([(a[key], b[key]) for a, b in self.games])
            print(
                key,
                *(
                    round(v, 3)
                    for v in (
                        stats.mean(values),
                        stats.stdev(values),
                        cuts[0],
                        cuts[4],
                        cuts[8],
                        across,
                    )
                ),
            )
        both = [(a, b) for game in self.games for a, b in (game, game[::-1])]
        for left, right in (
            ("drives", "plays"),
            ("attempts", "carries"),
            ("TD", "FG"),
            ("TD", "XP"),
            ("carries", "rush yards"),
            ("attempts", "pass yards"),
        ):
            own = estimate([(a[left], a[right]) for a, _ in both])
            opposite = estimate([(a[left], b[right]) for a, b in both])
            print(left, right, "own", round(own, 3), "opposite", round(opposite, 3))
        for k, gaps in self.gaps.items():
            print(
                k,
                "absolute gap > .01",
                sum(abs(g) > 0.01 for g in gaps),
                "max",
                max(map(abs, gaps)),
            )
        for k, c in self.touches.items():
            print(k, c, "ratio", c["squared"] / c["binomial"])
        print("negative receiving TDs", len(self.negatives), self.negatives)
        print("reproduced by subtraction", self.negative_residuals)
        print("points allowed below bracket minimum", self.tiers)
        ordered = sorted(self.fumbles, key=lambda row: -abs(row[0] - row[1]))
        for fraction in (1, 0.25, 0.1):
            group = ordered[: round(len(ordered) * fraction)]
            errors = [
                math.sqrt(
                    stats.mean((w * a + (1 - w) * b - y) ** 2 for a, b, y in group)
                )
                for w in (1, 0, 0.5)
            ]
            print(
                "fumbles lost, n and RMSE from losses, recoveries, average",
                len(group),
                *errors,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    for start in (2018, 2022):
        study = Study()
        for year in range(start, start + 4):
            season = Season(args.directory / f"{year}.json.gz")
            counts = drives(args.directory / f"pbp-{year}.csv.gz", season)
            study.season(season, counts)
        print(start, "to", start + 3)
        study.report()


if __name__ == "__main__":
    main()
