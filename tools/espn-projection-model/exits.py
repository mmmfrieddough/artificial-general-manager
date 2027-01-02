"""Fit how often a back, receiver, or tight end is hurt during a game, and how long
he stays out."""

import argparse
import csv
import gzip
import re
from collections import Counter, defaultdict
from functools import partial
from itertools import groupby
from multiprocessing import Pool
from operator import itemgetter
from pathlib import Path

import numpy as np
from fantasy_engine.play_by_play.injuries import SNAPS
from game_cases import player_ids
from games import POSITIONS
from live_cases import RB, TE, WR, past_season, projection
from live_odds import POOL
from replay import read_plays
from returns import fit as fit_returns
from returns import waits

HURT = (RB, WR, TE)
"""The positions, in the order of the rows the game model expects."""

EARLY = 0.65
"""Exits are looked up where a player had less than this share of his usual snaps."""


def read(path):
    with gzip.open(path, "rt") as f:
        yield from csv.DictReader(f)


def players(directory):
    with (directory / "players.csv").open() as f:
        return {int(r["espn_id"]): r for r in csv.DictReader(f) if r["espn_id"]}


def announced(directory, year, games, names):
    """The plays on which each player was announced hurt or back, by game."""
    found = {}
    roles = ("passer", "rusher", "receiver")
    named = [(f"{role}_player_id", f"{role}_player_name") for role in roles]
    plays = read_plays(
        directory / f"pbp-{year}.csv.gz", ("desc", *(c for pair in named for c in pair))
    )
    ids = player_ids(directory / "players.csv")
    for key, group in groupby(plays, itemgetter("game_id")):
        if key not in games:
            continue
        rows = list(group)
        for side, roster in enumerate(games[key].sides):
            club = rows[0]["away_team" if side else "home_team"]
            labels = defaultdict(set)
            for pid in roster:
                if pid in names:
                    labels[names[pid]["short_name"]].add(pid)
            # The player list leaves out some names and spells others differently.
            for row in rows:
                for who, name in named:
                    pid = ids.get(row[who])
                    if pid in roster:
                        labels[row[name]].add(pid)
            for i, row in enumerate(rows):
                for name, event in re.findall(
                    rf"\b{club}-\d+-(.+?) (was injured|has returned)", row["desc"]
                ):
                    if len(labels[name]) == 1:
                        history = found.setdefault((key, *labels[name]), [])
                        history.append((i, event == "was injured"))
    return found


def cases(directory, year):
    """Every startable player's games: his touches, snaps, and announcements."""
    past, _, _ = past_season(directory, year)
    games = {g.key: g for week in past.values() for g in week}
    names = players(directory)
    reports = announced(directory, year, games, names)
    shares = defaultdict(dict)
    for r in read(directory / f"snaps-{year}.csv.gz"):
        if r["game_type"] == "REG" and float(r["offense_pct"] or 0):
            shares[r["pfr_player_id"]][r["game_id"]] = float(r["offense_pct"])
    rows = []
    for week in past.values():
        pool = defaultdict(list)
        for g in week:
            for side, lines in enumerate(g.sides):
                for pid, line in lines.items():
                    if g.positions[pid] in HURT and pid not in g.absent:
                        pool[g.positions[pid]].append((projection(line), pid, g, side))
        for role, listed in pool.items():
            listed.sort(key=lambda x: -x[0])
            for _, pid, g, side in listed[: POOL[role]]:
                if pid not in names:
                    continue
                own = shares[names[pid]["pfr_id"]]
                others = [v for key, v in own.items() if key != g.key]
                if g.key not in own or len(others) < 3:
                    continue
                quarters = {s[0]: min(s[1], 4) - 1 for s in g.states}
                downs = [(i, d) for i, club, d in g.downs if club == side]
                line = g.sides[side][pid]
                rows.append(
                    {
                        "year": year,
                        "game": g.key,
                        "player": pid,
                        "name": names[pid]["display_name"],
                        "position": role,
                        "work": line[23] + line[58],
                        # Both by the play's place in the game, in order.
                        "touched": {i: pid in (d.runner, d.target) for i, d in downs},
                        "quarters": {i: quarters.get(i, 3) for i, _ in downs},
                        "played": own[g.key] / float(np.median(others)),
                        "reports": reports.get((g.key, pid), []),
                    }
                )
    return rows


def missed(directory, year):
    """How long announced injuries kept players other than quarterbacks out."""
    names = {
        pid: r["display_name"]
        for pid, r in players(directory).items()
        if r["display_name"]
    }
    return year, [row for qb, *row in waits(directory, year, names) if not qb]


def last_touch(row):
    """How many snaps his club had taken by his last carry or target."""
    places = (n for n, touched in enumerate(row["touched"].values(), 1) if touched)
    return max(places, default=0)


def announced_out(row):
    return bool(row["reports"]) and row["reports"][-1][1]


def suspected(row):
    """Whether his snaps fit an early exit that was not announced as final. He played
    much less than usual, and had no carry or target after they would have run out."""
    fits = last_touch(row) / len(row["touched"]) <= row["played"] + 0.15
    return row["played"] < EARLY and fits and not announced_out(row)


def gap(row):
    """The club's snaps between his last touch and the exit his own snaps imply."""
    return row["played"] * len(row["touched"]) - last_touch(row)


def looked_up():
    with Path(__file__).with_name("exits.csv").open(newline="") as f:
        return {(r["game"], int(r["player"])): r for r in csv.DictReader(f)}


def left_hurt(checked):
    return {
        key
        for key, r in checked.items()
        if r["cause"] == "hurt" and r["returned"] != "yes"
    }


def fit(rows, left, delays):
    """Chances on a touch and on any other snap by position, the rate in each quarter
    over the average, and how long an injury lasts."""

    def unannounced(row):
        seen = any(injured for _, injured in row["reports"])
        return not seen and (row["game"], row["player"]) in left

    when = np.zeros((2, 4))
    hurt = defaultdict(Counter)
    for row in rows:
        for i, touched in row["touched"].items():
            when[0, row["quarters"][i]] += touched
        for i, injured in row["reports"]:
            if injured:
                touched = row["touched"].get(i, False)
                hurt[row["position"]][touched] += 1
                if touched:
                    when[1, row["quarters"][i]] += 1
    clock = when[1] / when[0]
    clock /= clock.mean()
    # The share of the risk that falls before the last exit that can be found.
    early = np.interp(EARLY, np.arange(5) / 4, np.r_[0, clock.cumsum() / 4])

    # An injury on a touch ends his snaps right there. One away from the ball comes, on
    # average, a full interval between touches after his last. Exits announced on a
    # touch show how large the gap looks when it should be zero.
    known, offset, interval = [], [], []
    for row in rows:
        if not last_touch(row) or not row["work"]:
            continue
        if unannounced(row):
            offset.append(gap(row))
            interval.append(SNAPS / row["work"])
        elif (
            row["played"] < EARLY
            and announced_out(row)
            and row["touched"].get(row["reports"][-1][0])
        ):
            known.append(gap(row))
    away = (np.mean(offset) - np.mean(known)) / np.mean(interval)

    # The first delay is no snaps at all, and the game model leaves those injuries out.
    chances = []
    for role in HURT:
        mine = [row for row in rows if row["position"] == role]
        quiet = sum(map(unannounced, mine)) / early
        seen = hurt[role].total() * (1 - delays[0])
        touches = sum(sum(row["touched"].values()) for row in mine)
        others = sum(len(row["touched"]) for row in mine) - touches
        on_touch = hurt[role][True] * (1 - delays[0]) + quiet * (1 - away)
        chances.append([on_touch / touches, (seen + quiet - on_touch) / others])
        print(
            f"  {POSITIONS[role]}: {len(mine)} games, {hurt[role].total()} announced, "
            f"{quiet * early:.0f} looked up; hurt in {(seen + quiet) / len(mine):.3f}"
            " of games"
        )
    lasting = delays[1:] * sum(places.total() for places in hurt.values())
    lasting[-1] += sum(map(unannounced, rows)) / early
    print(f"  unannounced exits away from the ball: {away:.2f}")
    return np.array(chances), clock, lasting / lasting.sum()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--unchecked",
        action="store_true",
        help="list the suspected exits that exits.csv does not explain yet",
    )
    args = parser.parse_args()
    years = [
        y
        for y in range(2018, 2027)
        if all(
            args.directory.joinpath(name).exists()
            for name in (f"{y}.json.gz", f"pbp-{y}.csv.gz", f"snaps-{y}.csv.gz")
        )
    ]
    checked = looked_up()
    with Pool(4) as pool:
        found = pool.map(partial(cases, args.directory), years)
        rows = [row for season in found for row in season]
        if args.unchecked:
            for row in rows:
                if suspected(row) and (row["game"], row["player"]) not in checked:
                    print(
                        row["game"], row["player"], row["name"], round(row["played"], 2)
                    )
            return
        misses = dict(pool.map(partial(missed, args.directory), years))
    left = left_hurt(checked)
    for last in (2021, 2025):
        print("Through", last)
        delays = fit_returns(
            [row for year, found in misses.items() if year <= last for row in found],
            announcements=False,
        )
        chances, clock, lasting = fit(
            [row for row in rows if row["year"] <= last], left, delays
        )
        print("  chances", chances.round(5).tolist())
        print("  by quarter", clock.round(3).tolist())
        print("  out for 1 snap, 5, or the rest", lasting.round(4).tolist())


if __name__ == "__main__":
    main()
