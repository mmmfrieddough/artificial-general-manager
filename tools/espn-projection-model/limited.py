"""Compare players who play through an injury, or come back from one, with what ESPN
projected for them, and fit how often they get a limited role."""

import argparse
import csv
import gzip
from collections import defaultdict
from functools import partial
from itertools import chain
from multiprocessing import Pool
from operator import itemgetter
from pathlib import Path

import numpy as np
from exits import HURT, announced_out, cases, players, read
from model import QB, RB, TE, WR, Season

POSITIONS = {QB: "QB", RB: "RB", WR: "WR", TE: "TE"}
LIMITED = 0.7
"""A limited role is less than this share of a player's usual snaps."""

STATS = {
    "targets": 58,
    "catches": 53,
    "yards": 42,
    "touchdowns": 43,
    "end zone targets": "end zone",
}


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
            # The mean would fall after a game he left hurt.
            usual = np.median([weeks[w][0] for w in before])
            points, line = projected[pid, week]
            if usual < 0.5 or points < 6:
                continue
            result, stats = actual.get((pid, week), (0, {}))
            report = reports.get((pid, week))
            # A traded player can have had his bye with the earlier club.
            earlier = club_games[weeks[before[-1]][1]]
            games = [w for w in club_games[club] if w < week and w in earlier]
            absences = [w for w in games if w > min(weeks) and w not in weeks]
            recent = [projected[pid, w] for w in before if (pid, w) in projected]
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
                    "injury": (
                        report["report_primary_injury"]
                        or report["practice_primary_injury"]
                    ).lower()
                    if report
                    else "",
                    "missed": sum(w > before[-1] for w in games),
                    "late": any(w < min(weeks) for w in games),
                    "last": weeks[before[-1]][0]
                    / (
                        np.median([weeks[w][0] for w in before[:-1]])
                        if before[1:]
                        else 1
                    ),
                    # His games since an absence. This is the first at 1.
                    "back": 1 + sum(w > max(absences) for w in weeks if w < week)
                    if absences
                    else 0,
                    "snaps": share / usual,
                    "projected": points,
                    "points": result,
                    "expected_work": sum(line.get(k, 0) for k in work),
                    "moved": points / np.mean([p for p, _ in recent])
                    if sum(p for p, _ in recent)
                    else None,
                    "work": sum(stats.get(k, 0) for k in work),
                    "line": line,
                    "stats": stats,
                }
            )
    return rows


def healthy(row):
    return not (row["listed"] or row["back"] or row["late"])


def quiet(row):
    """No designation, and nothing short of a full last practice."""
    return not (row["questionable"] or row["ruled"]) and row["practice"] in ("", "F")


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
    print(
        f"{'':46}games  points         work           limited  rest: points"
        "   under 1/3, over 5/4 of his projection"
    )
    for name, test in groups.items():
        mine = [r for r in rows if test(r)]
        rest = [r for r in mine if r["snaps"] >= LIMITED]
        points = itemgetter("points"), itemgetter("fair")
        work = itemgetter("work"), itemgetter("fair_work")
        low = np.mean([r["points"] < r["projected"] / 3 for r in mine])
        high = np.mean([r["points"] > 1.25 * r["projected"] for r in mine])
        print(
            f"{name:46}{len(mine):5}",
            signed(shortfall(mine, *points)),
            signed(shortfall(mine, *work)),
            f"{100 * (1 - len(rest) / len(mine)):6.1f}%",
            signed(shortfall(rest, *points)),
            f"{100 * low:5.1f}% {100 * high:5.1f}%",
            sep="  ",
        )


def causes(rows):
    """Split the points missing into more limited roles, and less within each kind."""
    for position in (None, *POSITIONS):
        share, scored = np.zeros((2, 2)), np.zeros((2, 2))
        for i, test in enumerate((itemgetter("questionable"), healthy)):
            mine = [r for r in rows if test(r) and position in (None, r["position"])]
            for j in (0, 1):
                part = [r for r in mine if (r["snaps"] >= LIMITED) == j]
                share[i, j] = len(part) / len(mine)
                scored[i, j] = sum(r["points"] for r in part) / sum(
                    r["fair"] for r in part
                )
        more = (share[0] - share[1]) @ scored[1]
        less = share[0] * (scored[0] - scored[1])
        print(
            f"  {POSITIONS.get(position, 'All'):4} more limited roles {100 * more:+.1f},"
            f" less in them {100 * less[0]:+.1f}, less in usual roles {100 * less[1]:+.1f}"
        )


def hurt(rows, found, checked):
    """How often a player left hurt, announced or looked up, where both were checked."""
    known = {(c["game"], c["player"]): announced_out(c) for c in found}
    for name, test in (
        ("Healthy", healthy),
        ("Questionable", itemgetter("questionable")),
    ):
        mine = [r for r in rows if r["position"] in HURT and test(r)]
        left = [
            known.get(k) or k in checked
            for r in mine
            if (k := (r["game"], r["player"])) in known
        ]
        rest = [
            r
            for r in mine
            if not known.get((r["game"], r["player"]))
            and (r["game"], r["player"]) not in checked
        ]
        points = shortfall(rest, itemgetter("points"), itemgetter("fair"))
        print(
            f"  {name}: {100 * np.mean(left):.1f}% of {len(left)} games;"
            f" points in games without an exit {signed(points)}"
        )


def quarters(directory, year):
    """Carries and targets by quarter, then targets in the end zone."""
    ids = {r["gsis_id"]: pid for pid, r in players(directory).items()}
    found = defaultdict(lambda: np.zeros(5))
    with gzip.open(directory / f"pbp-{year}.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["play_type"] in ("run", "pass") and r["qtr"] in ("1", "2", "3", "4"):
                for role in ("rusher_player_id", "receiver_player_id"):
                    if r[role] in ids:
                        found[r["game_id"], ids[r[role]]][int(r["qtr"]) - 1] += 1
                if r["receiver_player_id"] in ids and r["air_yards"]:
                    deep = float(r["air_yards"]) >= float(r["yardline_100"])
                    found[r["game_id"], ids[r["receiver_player_id"]]][4] += deep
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
        doubtful(row) and row["missed"] > 0,
    ]


def chances(rows):
    """Fit the chance of a limited role, and test it on each season left out."""
    rows = [r for r in rows if r["position"] != QB and (doubtful(r) or healthy(r))]
    x = np.array([features(r) for r in rows], float)
    y = np.array([r["snaps"] < LIMITED for r in rows], float)
    year, place = np.unique([r["week"] for r in rows], return_inverse=True)
    year = year[place] // 100
    loss = np.zeros((3, len(rows)))
    for i, columns in enumerate((3, 4, 5)):
        for left in np.unique(year):
            out = year == left
            beta = logistic(x[~out, :columns], y[~out])
            p = 1 / (1 + np.exp(-x[out, :columns] @ beta))
            loss[i, out] = -np.log(np.where(y[out] == 1, p, 1 - p))
    for name, gain in zip(
        ("in doubt", "and missed his last game"), np.diff(loss, axis=0)
    ):
        by_week = np.bincount(place, gain)
        spread = 1.96 * np.sqrt(len(by_week)) * by_week.std()
        by_year = [gain[year == y].sum().round(1).item() for y in np.unique(year)]
        print(
            f"  {name}: log loss {gain.sum():+.1f} ± {spread:.1f}, by season {by_year}"
        )
    for last in (2021, 2025):
        beta = logistic(x[year <= last, :4], y[year <= last])
        print(f"  through {last}", beta.round(2).tolist())
        for name, *role in (("RB", 1, 0), ("WR", 0, 0), ("TE", 0, 1)):
            usual, doubt = (
                1 / (1 + np.exp(-np.array([1, *role, flag]) @ beta)) for flag in (0, 1)
            )
            print(f"    {name}: {usual:.3f} healthy, {doubt:.3f} in doubt")


def choices(rows):
    """Set each player against the healthy ones ESPN has just below him."""
    pool = defaultdict(list)
    for r in rows:
        if healthy(r):
            pool[r["week"], r["position"]].append(r)
    for name, test in (("In doubt", doubtful), ("Healthy", healthy)):
        for low, high in ((0, 1), (1, 2), (2, 3)):
            weeks = defaultdict(list)
            for r in rows:
                others = [
                    o["points"]
                    for o in pool[r["week"], r["position"]]
                    if low < r["projected"] - o["projected"] <= high
                ]
                if r["position"] != QB and test(r) and others:
                    weeks[r["week"]].append(r["points"] - np.mean(others))
            count = sum(map(len, weeks.values()))
            mean = sum(map(sum, weeks.values())) / count
            error = sum((sum(w) - mean * len(w)) ** 2 for w in weeks.values())
            print(
                f"  {name}, ahead by {low} to {high}: outscored them by"
                f" {mean:+.2f} ± {1.96 * error**0.5 / count:.2f} in {count}"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    years = range(2018, 2026)
    with Pool(8) as pool:
        rows, found = (
            list(chain.from_iterable(pool.map(partial(f, args.directory), years)))
            for f in (season, cases)
        )
        touches = dict(
            chain.from_iterable(
                t.items() for t in pool.map(partial(quarters, args.directory), years)
            )
        )
    with Path(__file__).with_name("exits.csv").open(newline="") as f:
        checked = {
            (r["game"], int(r["player"]))
            for r in csv.DictReader(f)
            if r["cause"] == "hurt" and r["returned"] != "yes"
        }
    calibrate(rows)
    listed = itemgetter("questionable")
    roles = POSITIONS.items()
    groups = {
        "Healthy: unlisted, every game played": healthy,
        **{
            f"  healthy {name}": lambda r, p=p: healthy(r) and r["position"] == p
            for p, name in roles
        },
        "Questionable": listed,
        **{
            f"  {name}": lambda r, p=p: listed(r) and r["position"] == p
            for p, name in roles
        },
        "  did not practice": lambda r: listed(r) and r["practice"] == "D",
        "  limited practice": lambda r: listed(r) and r["practice"] == "L",
        "  full practice": lambda r: listed(r) and r["practice"] == "F",
        "  full practice, played last game": lambda r: (
            listed(r) and r["practice"] == "F" and not r["missed"]
        ),
        "  played last game": lambda r: listed(r) and not r["missed"],
        "  missed last game": lambda r: listed(r) and r["missed"],
        "  limited role last game": lambda r: listed(r) and r["last"] < LIMITED,
        "  projection cut 15% or more": lambda r: (
            listed(r) and r["moved"] is not None and r["moved"] < 0.85
        ),
        "  hamstring": lambda r: listed(r) and "hamstring" in r["injury"],
        "No designation, practice limited or missed": lambda r: (
            not (listed(r) or r["ruled"]) and r["practice"] in ("L", "D")
        ),
        "No designation, full practice, never absent": lambda r: (
            quiet(r) and r["listed"] and not r["back"]
        ),
        "  first game back": lambda r: quiet(r) and r["missed"],
        "  first game back after four or more": lambda r: quiet(r) and r["missed"] > 3,
        "  second or third game back": lambda r: quiet(r) and r["back"] in (2, 3),
        "  fourth game back or later": lambda r: quiet(r) and r["back"] > 3,
        "Unlisted, any earlier absence": lambda r: not r["listed"] and r["back"],
        "Unlisted, missed only his club's first games": lambda r: (
            not r["listed"] and r["late"] and not r["back"]
        ),
    }
    table(rows, groups)
    print("\nProjected work against his recent projections")
    for name, test in (
        ("Healthy", healthy),
        ("Questionable", listed),
        ("  missed last game", groups["  missed last game"]),
    ):
        print(
            f"  {name:18} {np.median([r['moved'] for r in rows if test(r) and r['moved']]):.3f}"
        )
    print("\nPoints a Questionable player misses, percent")
    causes(rows)
    print("\nLeft hurt")
    hurt(rows, found, checked)
    print("\nReceivers' stats against healthy ones, percent")
    receivers = [r for r in rows if r["position"] == WR]
    for r in receivers:
        # Set against projected touchdowns, as no target there is projected.
        r["stats"] |= {
            "end zone": touches.get((r["game"], r["player"]), np.zeros(5))[4]
        }
        r["line"] |= {"end zone": r["line"].get(43, 0)}
    for label, keep in (
        ("Questionable", listed),
        ("  2018 to 2021", lambda r: listed(r) and r["week"] < 202200),
        ("  2022 to 2025", lambda r: listed(r) and r["week"] > 202200),
        ("  usual role", lambda r: listed(r) and r["snaps"] >= LIMITED),
        ("Healthy, usual role", lambda r: healthy(r) and r["snaps"] >= LIMITED),
    ):
        out = []
        for name, stat in STATS.items():
            base = [r for r in receivers if healthy(r)]
            rate = sum(r["stats"].get(stat, 0) for r in base) / sum(
                r["line"].get(stat, 0) for r in base
            )
            pair = shortfall(
                [r for r in receivers if keep(r)],
                lambda r, s=stat: r["stats"].get(s, 0),
                lambda r, s=stat, k=rate: k * r["line"].get(s, 0),
            )
            out.append(f"{name} {signed(pair)}")
        print(f"  {label:20}", ", ".join(out))
    print("\nCarries and targets by quarter in limited roles, against expected")
    for name, test in (("Healthy", healthy), ("Questionable", listed)):
        mine = [
            r for r in rows if r["position"] != QB and test(r) and r["snaps"] < LIMITED
        ]
        work = sum(touches.get((r["game"], r["player"]), np.zeros(5)) for r in mine)
        expected = sum(r["fair_work"] for r in mine) / 4
        print(f"  {name:13}", (work[:4] / expected).round(2).tolist(), len(mine))
    print("\nChance of a limited role")
    chances(rows)
    print("\nAgainst healthy players projected a little lower, points")
    choices(rows)


if __name__ == "__main__":
    main()
