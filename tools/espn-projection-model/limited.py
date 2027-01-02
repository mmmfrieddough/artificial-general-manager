"""Compare players who play through an injury, or come back from one, with what ESPN
projected for them, and fit how often they get a limited role."""

import argparse
from collections import defaultdict
from functools import partial
from itertools import chain
from multiprocessing import Pool
from operator import itemgetter
from pathlib import Path

import numpy as np
from exits import announced_out, cases, left_hurt, looked_up, players, read
from fantasy_engine.play_by_play.parameters import expit
from fantasy_engine.play_by_play.roles import KEPT
from game_cases import player_ids
from live_odds import clustered
from model import QB, RB, TE, WR, Season

POSITIONS = {QB: "QB", RB: "RB", WR: "WR", TE: "TE"}
LIMITED = 0.7
"""A limited role is less than this share of a player's usual snaps."""

INJURIES = ("ankle", "knee", "hamstring", "shoulder", "groin", "hip", "concussion")
STATS = {
    "targets": 58,
    "catches": 53,
    "yards": 42,
    "touchdowns": 43,
    "end zone targets": "end zone",
}
"""ESPN's stat ids, and a key that `main` fills in from the plays."""


def season(directory, year):
    """Every game a regular played in, with what was known before it."""
    stored = Season(directory / f"{year}.json.gz")
    projected, actual = {}, {}
    for pid, week, source, points, _, stats in stored.rows:
        line = {int(k): v for k, v in stats.items()}
        if source == 1 and points:
            projected[pid, week] = points, line
        elif source == 0:
            actual[pid, week] = points, line
    by_snaps = {
        r["pfr_id"]: pid for pid, r in players(directory).items() if r["pfr_id"]
    }
    by_report = player_ids(directory / "players.csv")
    club_games = defaultdict(dict)
    played = defaultdict(dict)
    for r in read(directory / f"snaps-{year}.csv.gz"):
        if r["game_type"] != "REG":
            continue
        week = int(r["week"])
        club_games[r["team"]][week] = r["game_id"]
        if float(r["offense_snaps"]) and r["pfr_player_id"] in by_snaps:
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
        first = min(weeks)
        late = any(w < first for w in club_games[weeks[first][1]])
        # A traded player misses a game only where both of his clubs had one.
        gaps = [
            w
            for w in range(first, max(weeks))
            if w not in weeks
            and all(
                w in club_games[weeks[near][1]]
                for near in (
                    max(x for x in weeks if x < w),
                    min(x for x in weeks if x > w),
                )
            )
        ]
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
            report = reports.get((pid, week)) or defaultdict(str)
            absences = [w for w in gaps if w < week]
            recent = [projected[pid, w][0] for w in before if (pid, w) in projected]
            # Passes and carries, or carries and targets.
            work = (0, 23) if position == QB else (23, 58)
            rows.append(
                {
                    "week": 100 * year + week,
                    "key": (club_games[club][week], pid),
                    "position": position,
                    "listed": (pid, week) in reports,
                    "questionable": report["report_status"] == "Questionable",
                    "ruled": report["report_status"] in ("Out", "Doubtful"),
                    "practice": report["practice_status"].strip()[:1],
                    "injury": (
                        report["report_primary_injury"]
                        or report["practice_primary_injury"]
                    ).lower(),
                    "missed": sum(w > before[-1] for w in absences),
                    "late": late,
                    "last": weeks[before[-1]][0]
                    / (
                        np.median([weeks[w][0] for w in before[:-1]])
                        if before[1:]
                        else np.nan
                    ),
                    # His games since an absence. This is the first at 1.
                    "back": 1 + sum(w > max(absences) for w in weeks if w < week)
                    if absences
                    else 0,
                    "snaps": share / usual,
                    "projected": points,
                    "points": result,
                    "expected_work": sum(line.get(k, 0) for k in work),
                    "moved": points / np.mean(recent) if recent else np.nan,
                    "work": sum(stats.get(k, 0) for k in work),
                    "line": line,
                    "stats": stats,
                }
            )
    return rows


def healthy(row):
    return not (row["listed"] or row["back"] or row["late"])


questionable = itemgetter("questionable")
GROUPS = (("Healthy", healthy), ("Questionable", questionable))


def quiet(row):
    """No designation, and nothing short of a full last practice."""
    return not (row["questionable"] or row["ruled"]) and row["practice"] in ("", "F")


def doubtful(row):
    """Questionable, with no full last practice on record."""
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


def shortfall(rows, got="points", expected="fair"):
    """Percent over or under, with weeks as the unit for its 95% interval."""
    got, expected = (np.array([r[k] for r in rows]) for k in (got, expected))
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
        print(
            f"{name:46}{len(mine):5}",
            signed(shortfall(mine)),
            signed(shortfall(mine, "work", "fair_work")),
            f"{100 * (1 - len(rest) / len(mine)):6.1f}%",
            signed(shortfall(rest)),
            f"{100 * np.mean([r['points'] < r['projected'] / 3 for r in mine]):5.1f}%",
            f"{100 * np.mean([r['points'] > 1.25 * r['projected'] for r in mine]):5.1f}%",
            sep="  ",
        )


def causes(rows):
    """Split the points missing into more limited roles, and less within each kind."""
    for position in (None, *POSITIONS):
        share, scored = np.zeros((2, 2)), np.zeros((2, 2))
        for i, test in enumerate((questionable, healthy)):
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


def hurt(rows, found, exits):
    """How often a player left hurt, announced or looked up, where both were checked."""
    known = {(c["game"], c["player"]) for c in found}
    for name, test in GROUPS:
        mine = [r for r in rows if r["position"] != QB and test(r)]
        left = [r["key"] in exits for r in mine if r["key"] in known]
        points = shortfall([r for r in mine if r["key"] in known - exits])
        print(
            f"  {name}: {100 * np.mean(left):.1f}% of {len(left)} games;"
            f" points in games without an exit {signed(points)}"
        )


def quarters(directory, year):
    """Carries and targets by quarter, then targets in the end zone."""
    ids = player_ids(directory / "players.csv")
    found = defaultdict(lambda: np.zeros(5))
    for r in read(directory / f"pbp-{year}.csv.gz"):
        if r["play_type"] in ("run", "pass") and r["qtr"] in ("1", "2", "3", "4"):
            for role in ("rusher_player_id", "receiver_player_id"):
                if r[role] in ids:
                    found[r["game_id"], ids[r[role]]][int(r["qtr"]) - 1] += 1
            if r["receiver_player_id"] in ids and r["air_yards"]:
                deep = float(r["air_yards"]) >= float(r["yardline_100"])
                found[r["game_id"], ids[r["receiver_player_id"]]][4] += deep
    return list(found.items())


def logistic(x, y):
    """Coefficients with a light penalty on all but the intercept."""
    beta = np.zeros(x.shape[1])
    penalty = np.r_[0, np.full(len(beta) - 1, 2)]
    for _ in range(30):
        p = expit(x @ beta)
        beta -= np.linalg.solve(
            (x.T * p * (1 - p)) @ x + np.diag(penalty), x.T @ (p - y) + penalty * beta
        )
    return beta


def chances(rows):
    """Fit the chance of a limited role, and test it on each season left out."""
    rows = [r for r in rows if r["position"] != QB and (doubtful(r) or healthy(r))]
    x = np.array(
        [
            [
                1,
                r["position"] == RB,
                r["position"] == TE,
                doubtful(r),
                doubtful(r) and r["missed"] > 0,
            ]
            for r in rows
        ],
        float,
    )
    y = np.array([r["snaps"] < LIMITED for r in rows], float)
    year, place = np.unique([r["week"] for r in rows], return_inverse=True)
    year = year[place] // 100
    loss = np.zeros((3, len(rows)))
    for i, columns in enumerate((3, 4, 5)):
        for left in np.unique(year):
            out = year == left
            beta = logistic(x[~out, :columns], y[~out])
            p = expit(x[out, :columns] @ beta)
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
            usual, doubt = (expit(np.array([1, *role, flag]) @ beta) for flag in (0, 1))
            print(f"    {name}: {usual:.3f} healthy, {doubt:.3f} in doubt")


def kept_roles(rows, touches, exits):
    """Fit what the game model draws for a player in doubt: the chance he keeps each
    share of his usual snaps, and how that share falls through the game.

    His snaps are taken to be a healthy player's times the share he keeps, so the quiet
    games that healthy players also have do not count as limited roles."""
    bands = np.r_[np.arange(0, 1.3, 0.1), np.inf]

    def spread(snaps):
        # Half a game over all the bands, so that none is impossible.
        counts = np.histogram(snaps, bands)[0] + 0.5 / (len(bands) - 1)
        return counts / counts.sum()

    likely = []
    for position in (RB, WR, TE):
        mine = [r for r in rows if r["position"] == position]
        usual = np.array([r["snaps"] for r in mine if healthy(r)])
        snaps = [r["snaps"] for r in mine if doubtful(r)]
        by_role = np.array([spread(usual * share) for share in KEPT])
        likely.append(by_role[:, np.searchsorted(bands, snaps, "right") - 1])
    likely = np.hstack(likely)
    chance = np.full(len(KEPT), 1 / len(KEPT))
    # Expectation maximization, with one extra game in every role.
    for _ in range(2000):
        role = chance[:, None] * likely
        chance = (role / role.sum(0)).sum(1) + 1
        chance /= chance.sum()
    print("  keeps", dict(zip(KEPT.tolist(), chance.round(3).tolist())))

    def quarterly(test):
        # The game model draws new injuries itself.
        mine = [
            r
            for r in rows
            if r["position"] != QB
            and doubtful(r)
            and r["key"] not in exits
            and test(r["snaps"])
        ]
        work = sum(touches[r["key"]][:4] for r in mine)
        return work / sum(r["fair_work"] for r in mine)

    share = quarterly(lambda x: x < LIMITED) / quarterly(lambda x: x >= 0.85)
    power = np.log(share) / np.log(share.mean())
    print("  power of that share by quarter", power.round(2).tolist())


def choices(rows):
    """Set each player against the healthy ones ESPN has just below him."""
    pool = defaultdict(list)
    for r in rows:
        if healthy(r):
            pool[r["week"], r["position"]].append(r)
    for name, test in (("In doubt", doubtful), ("Healthy", healthy)):
        for low, high in ((0, 1), (1, 2), (2, 3)):
            weeks, leads = [], []
            for r in rows:
                others = [
                    o["points"]
                    for o in pool[r["week"], r["position"]]
                    if low < r["projected"] - o["projected"] <= high
                ]
                if r["position"] != QB and test(r) and others:
                    weeks.append(r["week"])
                    leads.append(r["points"] - np.mean(others))
            mean, error = clustered(weeks, np.array(leads))
            print(
                f"  {name}, ahead by {low} to {high}: outscored them by"
                f" {mean:+.2f} ± {error:.2f} in {len(leads)}"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    years = range(2018, 2026)
    with Pool(8) as pool:
        rows, found, touches = (
            list(chain.from_iterable(pool.map(partial(f, args.directory), years)))
            for f in (season, cases, quarters)
        )
    touches = defaultdict(lambda: np.zeros(5), touches)
    exits = left_hurt(looked_up()) | {
        (c["game"], c["player"]) for c in found if announced_out(c)
    }
    calibrate(rows)
    roles = POSITIONS.items()
    groups = {
        "Healthy: unlisted, every game played": healthy,
        **{
            f"  healthy {name}": lambda r, p=p: healthy(r) and r["position"] == p
            for p, name in roles
        },
        "Questionable": questionable,
        **{
            f"  {name}": lambda r, p=p: questionable(r) and r["position"] == p
            for p, name in roles
        },
        "  did not practice": lambda r: questionable(r) and r["practice"] == "D",
        "  limited practice": lambda r: questionable(r) and r["practice"] == "L",
        "  full practice": lambda r: questionable(r) and r["practice"] == "F",
        "  full practice, played last game": lambda r: (
            questionable(r) and r["practice"] == "F" and not r["missed"]
        ),
        "  played last game": lambda r: questionable(r) and not r["missed"],
        "  missed last game": lambda r: questionable(r) and r["missed"],
        "  limited role last game": lambda r: questionable(r) and r["last"] < LIMITED,
        "  projection cut 15% or more": lambda r: questionable(r) and r["moved"] < 0.85,
        **{
            f"  {part}": lambda r, part=part: questionable(r) and part in r["injury"]
            for part in INJURIES
        },
        "No designation, practice limited or missed": lambda r: (
            not (questionable(r) or r["ruled"]) and r["practice"] in ("L", "D")
        ),
        "No designation, full practice, never absent": lambda r: (
            quiet(r) and r["listed"] and not (r["back"] or r["late"])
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
    print("\nProjection over his average in the last four games, median")
    for name, test in (
        *GROUPS,
        ("  missed last game", groups["  missed last game"]),
    ):
        print(f"  {name:18} {np.nanmedian([r['moved'] for r in rows if test(r)]):.3f}")
    print("\nPoints a Questionable player misses, percent")
    causes(rows)
    print("\nLeft hurt")
    hurt(rows, found, exits)
    print("\nReceivers' stats against healthy ones, percent")
    receivers = [r for r in rows if r["position"] == WR]
    for r in receivers:
        # ESPN projects no end zone targets, so projected touchdowns stand in.
        r["stats"]["end zone"] = touches[r["key"]][4]
        r["line"]["end zone"] = r["line"].get(43, 0)
    base = [r for r in receivers if healthy(r)]
    for name, stat in STATS.items():
        rate = sum(r["stats"].get(stat, 0) for r in base) / sum(
            r["line"].get(stat, 0) for r in base
        )
        for r in receivers:
            r[name] = r["stats"].get(stat, 0)
            r["fair " + name] = rate * r["line"].get(stat, 0)
    for label, keep in (
        ("Questionable", questionable),
        ("  2018 to 2021", lambda r: questionable(r) and r["week"] < 202200),
        ("  2022 to 2025", lambda r: questionable(r) and r["week"] > 202200),
        ("  usual role", lambda r: questionable(r) and r["snaps"] >= LIMITED),
        ("Healthy, usual role", lambda r: healthy(r) and r["snaps"] >= LIMITED),
    ):
        mine = [r for r in receivers if keep(r)]
        out = [f"{k} {signed(shortfall(mine, k, 'fair ' + k))}" for k in STATS]
        print(f"  {label:20}", ", ".join(out))
    print("\nCarries and targets by quarter in limited roles, against expected")
    for name, test in GROUPS:
        mine = [
            r for r in rows if r["position"] != QB and test(r) and r["snaps"] < LIMITED
        ]
        work = sum(touches[r["key"]] for r in mine)
        expected = sum(r["fair_work"] for r in mine) / 4
        print(f"  {name:13}", (work[:4] / expected).round(2).tolist(), len(mine))
    print("\nChance of a limited role")
    chances(rows)
    print("\nRoles the game model draws for a player in doubt")
    for last in (2021, 2025):
        print(f"  through {last}")
        kept_roles([r for r in rows if r["week"] // 100 <= last], touches, exits)
    print("\nAgainst healthy players projected a little lower, points")
    choices(rows)


if __name__ == "__main__":
    main()
