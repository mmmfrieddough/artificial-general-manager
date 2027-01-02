"""Compare players who play through an injury, or come back from one, with what ESPN
projected for them, and fit how often they get a limited role."""

import argparse
import csv
import gzip
from collections import defaultdict
from functools import partial
from itertools import pairwise
from multiprocessing import Pool
from operator import itemgetter
from pathlib import Path

import numpy as np
from exits import players, read
from model import QB, RB, TE, WR, Season

POSITIONS = {QB: "QB", RB: "RB", WR: "WR", TE: "TE"}
LIMITED = 0.7
"""A limited role is less than this share of a player's usual snaps."""

STATS = {"targets": 58, "catches": 53, "yards": 42, "touchdowns": 43}


def season(directory, year):
    """Every game a regular played in, with what was known before it."""
    stored = Season(directory / f"{year}.json.gz")
    projected, actual = {}, {}
    for pid, week, source, points, _, stats in stored.rows:
        line = {int(k): v for k, v in stats.items()}
        if source == 1 and len(line) > 1:
            projected[pid, week] = points or 0, line
        elif source == 0 and line:
            actual[pid, week] = points or 0, line
    listed = players(directory)
    by_snaps = {r["pfr_id"]: pid for pid, r in listed.items() if r["pfr_id"]}
    by_report = {r["gsis_id"]: pid for pid, r in listed.items()}
    club_games = defaultdict(dict)
    played = defaultdict(dict)
    for r in read(directory / f"snaps-{year}.csv.gz"):
        if r["game_type"] != "REG":
            continue
        week = int(r["week"])
        club_games[r["team"]][week] = r["game_id"]
        if float(r["offense_snaps"] or 0) and r["pfr_player_id"] in by_snaps:
            share = float(r["offense_pct"]), r["team"]
            played[by_snaps[r["pfr_player_id"]]][week] = share
    reports = {
        (by_report[r["gsis_id"]], int(r["week"])): r
        for r in read(directory / f"injuries-{year}.csv.gz")
        if r["game_type"] == "REG" and r["gsis_id"] in by_report
    }
    last = 17 if year < 2021 else 18
    rows = []
    for pid, weeks in played.items():
        position = stored.pos(pid)
        for week, (share, club) in weeks.items():
            before = sorted(w for w in weeks if w < week)[-4:]
            # Starters rest in the last week.
            if (
                position not in POSITIONS
                or not before
                or week == last
                or (pid, week) not in projected
            ):
                continue
            usual = np.mean([weeks[w][0] for w in before])
            points, line = projected[pid, week]
            if usual < 0.5 or points < 6:
                continue
            result, stats = actual.get((pid, week), (0, {}))
            report = reports.get((pid, week))
            games = [w for w in club_games[club] if w < week]
            absences = [w for w in games if w > min(weeks) and w not in weeks]
            work = (0, 23) if position == QB else (23, 58)
            rows.append(
                {
                    "week": 100 * year + week,
                    "game": club_games[club][week],
                    "player": pid,
                    "position": position,
                    "listed": report is not None,
                    "questionable": bool(report)
                    and report["report_status"] == "Questionable",
                    "ruled": bool(report)
                    and report["report_status"] in ("Out", "Doubtful"),
                    "practice": report["practice_status"].strip()[:1] if report else "",
                    "missed": any(w > before[-1] for w in games),
                    # His games since an absence. This is the first at 1.
                    "back": 1 + sum(w > max(absences) for w in weeks if w < week)
                    if absences
                    else 0,
                    "snaps": share / usual,
                    "projected": points,
                    "points": result,
                    "expected_work": sum(line.get(k, 0) for k in work),
                    "work": sum(stats.get(k, 0) for k in work),
                    "line": line,
                    "stats": stats,
                }
            )
    return rows


def healthy(row):
    return not row["listed"] and not row["back"]


def doubtful(row):
    """Questionable, and short of a full last practice."""
    return row["questionable"] and row["practice"] != "F"


def calibrate(rows):
    """What a healthy player with the same projection gets, by position."""
    for position in POSITIONS:
        mine = [r for r in rows if r["position"] == position]
        base = [r for r in mine if healthy(r)]
        for ours, theirs, out in (
            ("projected", "points", "fair"),
            ("expected_work", "work", "fair_work"),
        ):
            line = np.polyfit([r[ours] for r in base], [r[theirs] for r in base], 1)
            for r in mine:
                r[out] = float(np.polyval(line, r[ours]))


def shortfall(rows, got, expected):
    """Percent over or under, with weeks as the unit for its 95% interval."""
    got, expected = (np.array([f(r) for r in rows], float) for f in (got, expected))
    _, week = np.unique([r["week"] for r in rows], return_inverse=True)
    ratio = got.sum() / expected.sum()
    miss = np.bincount(week, got - ratio * expected)
    return 100 * (ratio - 1), 196 * np.sqrt((miss**2).sum()) / expected.sum()


def signed(pair):
    return "{:+6.1f} ± {:4.1f}".format(*pair)


def table(rows, groups):
    print(f"{'':44}games  points         work           limited  rest: points")
    for name, test in groups.items():
        mine = [r for r in rows if test(r)]
        rest = [r for r in mine if r["snaps"] >= LIMITED]
        points = itemgetter("points"), itemgetter("fair")
        work = itemgetter("work"), itemgetter("fair_work")
        print(
            f"{name:44}{len(mine):5}",
            signed(shortfall(mine, *points)),
            signed(shortfall(mine, *work)),
            f"{100 * (1 - len(rest) / len(mine)):6.1f}%",
            signed(shortfall(rest, *points)),
            sep="  ",
        )


def causes(rows):
    """Split the points missing into fewer snaps, and less on the same snaps."""
    edges = (0, 0.25, 0.5, LIMITED, 0.85, 1, 1.15, 99)
    for position in (None, *POSITIONS):
        mine, base = (
            [r for r in rows if test(r) and position in (None, r["position"])]
            for test in (itemgetter("questionable"), healthy)
        )
        fewer = less = 0.0
        for low, high in pairwise(edges):
            a, b = ([r for r in g if low <= r["snaps"] < high] for g in (mine, base))
            if a and b:
                hurt, usual = (
                    sum(r["points"] for r in g) / sum(r["fair"] for r in g)
                    for g in (a, b)
                )
                fewer += (len(a) / len(mine) - len(b) / len(base)) * usual
                less += len(a) / len(mine) * (hurt - usual)
        name = POSITIONS.get(position, "All")
        print(
            f"  {name:4} fewer snaps {100 * fewer:+.1f}, same snaps {100 * less:+.1f}"
        )


def quarters(directory, year):
    """Carries and targets by quarter."""
    ids = {r["gsis_id"]: pid for pid, r in players(directory).items()}
    found = defaultdict(lambda: np.zeros(4))
    with gzip.open(directory / f"pbp-{year}.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["play_type"] in ("run", "pass") and r["qtr"] in ("1", "2", "3", "4"):
                for role in ("rusher_player_id", "receiver_player_id"):
                    if r[role] in ids:
                        found[r["game_id"], ids[r[role]]][int(r["qtr"]) - 1] += 1
    return dict(found)


def logistic(x, y):
    """Coefficients with a light penalty on all but the intercept."""
    beta = np.zeros(x.shape[1])
    beta[0] = -2.5
    penalty = np.r_[1e-9, np.full(len(beta) - 1, 2.0)]
    for _ in range(30):
        p = 1 / (1 + np.exp(-x @ beta))
        beta -= np.linalg.solve(
            (x.T * p * (1 - p)) @ x + np.diag(penalty), x.T @ (p - y) + penalty * beta
        )
    return beta


def features(row):
    return [
        1,
        row["position"] == RB,
        row["position"] == TE,
        doubtful(row),
        doubtful(row) and row["missed"],
    ]


def chances(rows):
    """Fit the chance of a limited role, and test it on each season left out."""
    rows = [
        r
        for r in rows
        if r["position"] != QB
        and (doubtful(r) or not (r["questionable"] or r["missed"] or r["ruled"]))
    ]
    x = np.array([features(r) for r in rows], float)
    y = np.array([r["snaps"] < LIMITED for r in rows], float)
    week = np.array([r["week"] for r in rows])
    gain = np.zeros(len(rows))
    for year in np.unique(week // 100):
        out = week // 100 == year
        loss = []
        for columns in (3, 5):
            beta = logistic(x[~out, :columns], y[~out])
            p = 1 / (1 + np.exp(-x[out, :columns] @ beta))
            loss.append(-np.log(np.where(y[out] == 1, p, 1 - p)))
        gain[out] = loss[1] - loss[0]
    _, place = np.unique(week, return_inverse=True)
    by_week = np.bincount(place, gain)
    spread = 1.96 * np.sqrt(len(by_week)) * by_week.std()
    print(f"  log loss on left-out seasons {gain.sum():+.1f} ± {spread:.1f}")
    for last in (2021, 2025):
        beta = logistic(x[week // 100 <= last], y[week // 100 <= last])
        print(f"  through {last}", beta.round(2).tolist())
        for name, *role in (("RB", 1, 0), ("WR", 0, 0), ("TE", 0, 1)):
            usual, played, missed = (
                1 / (1 + np.exp(-np.array([1, *role, *flags]) @ beta))
                for flags in ((0, 0), (1, 0), (1, 1))
            )
            print(
                f"    {name}: {usual:.3f} healthy, {played:.3f} in doubt,"
                f" {missed:.3f} and missed his last game"
            )


def choices(rows):
    """Set each player against the healthy ones ESPN has just below him."""
    pool = defaultdict(list)
    for r in rows:
        if healthy(r):
            pool[r["week"], r["position"]].append(r)
    for name, test in (("In doubt", doubtful), ("Healthy", healthy)):
        for low, high in ((0, 1), (1, 2), (2, 3)):
            margins = [
                r["points"] - np.mean([o["points"] for o in others])
                for r in rows
                if r["position"] != QB and test(r)
                if (
                    others := [
                        o
                        for o in pool[r["week"], r["position"]]
                        if low < r["projected"] - o["projected"] <= high
                    ]
                )
            ]
            error = 1.96 * np.std(margins) / len(margins) ** 0.5
            print(
                f"  {name}, ahead by {low} to {high}: outscored them by"
                f" {np.mean(margins):+.2f} ± {error:.2f} in {len(margins)}"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    years = range(2018, 2026)
    with Pool(8) as pool:
        rows = [r for s in pool.map(partial(season, args.directory), years) for r in s]
        touches = {}
        for found in pool.map(partial(quarters, args.directory), years):
            touches |= found
    calibrate(rows)
    listed = itemgetter("questionable")

    def quiet(r):
        return not (r["questionable"] or r["ruled"]) and r["practice"] in ("", "F")

    groups = {
        "Healthy: not listed, no absence this season": healthy,
        "Questionable": listed,
        **{
            f"  {name}": lambda r, p=p: r["questionable"] and r["position"] == p
            for p, name in POSITIONS.items()
        },
        "  did not practice": lambda r: listed(r) and r["practice"] == "D",
        "  limited practice": lambda r: listed(r) and r["practice"] == "L",
        "  limited practice, played last game": lambda r: (
            listed(r) and r["practice"] == "L" and not r["missed"]
        ),
        "  full practice, played last game": lambda r: (
            listed(r) and r["practice"] == "F" and not r["missed"]
        ),
        "  full practice, missed last game": lambda r: (
            listed(r) and r["practice"] == "F" and r["missed"]
        ),
        "  missed last game": lambda r: listed(r) and r["missed"],
        "No designation, unlisted or full practice": lambda r: (
            quiet(r) and not healthy(r)
        ),
        "  listed, played last game": lambda r: (
            quiet(r) and r["listed"] and not r["missed"]
        ),
        "  first game back": lambda r: quiet(r) and r["missed"],
        "  second or third game back": lambda r: quiet(r) and r["back"] in (2, 3),
    }
    table(rows, groups)
    print("\nPoints a Questionable player misses, percent")
    causes(rows)
    print("\nQuestionable receivers' stats against healthy ones, percent")
    receivers = [r for r in rows if r["position"] == WR]
    for label, keep in (
        ("all", lambda r: True),
        ("85%+ of snaps", lambda r: r["snaps"] >= 0.85),
    ):
        out = []
        for name, stat in STATS.items():
            base = [r for r in receivers if healthy(r)]
            rate = sum(r["stats"].get(stat, 0) for r in base) / sum(
                r["line"].get(stat, 0) for r in base
            )
            pair = shortfall(
                [r for r in receivers if listed(r) and keep(r)],
                lambda r, s=stat: r["stats"].get(s, 0),
                lambda r, s=stat, k=rate: k * r["line"].get(s, 0),
            )
            out.append(f"{name} {signed(pair)}")
        print(f"  {label:14}", ", ".join(out))
    print("\nCarries and targets by quarter in limited roles, against expected")
    for name, test in (("healthy", healthy), ("Questionable", listed)):
        mine = [
            r for r in rows if r["position"] != QB and test(r) and r["snaps"] < LIMITED
        ]
        work = sum(touches.get((r["game"], r["player"]), np.zeros(4)) for r in mine)
        expected = sum(r["fair_work"] for r in mine) / 4
        print(f"  {name:13}", (work / expected).round(2).tolist(), len(mine))
    print("\nChance of a limited role")
    chances(rows)
    print("\nAgainst healthy players projected a little lower, points")
    choices(rows)


if __name__ == "__main__":
    main()
