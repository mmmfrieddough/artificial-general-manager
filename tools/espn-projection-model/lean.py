"""How far ESPN's weekly projections run from results, by season and by the kind of
game: who finished it, who was favored, and how many points were expected."""

import argparse
import csv
import gzip
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import numpy as np
from game_cases import player_ids
from games import included, nflverse_clubs
from live_odds import POOL, clustered, shown
from model import QB, RB, TE, WR, Season
from replay import read_plays
from skeleton import placed_lines

SEASONS = range(2018, 2027)
RECENT = 4
"""Earlier games a player's usual share of the snaps is read from."""


@dataclass
class Start:
    """One startable player's week."""

    week: int
    position: int
    player: int
    projected: float
    miss: float
    """His result less his projection."""

    favored: float
    """Points his club was favored by when betting closed."""

    total: float
    """Points expected of both clubs."""

    finished: bool
    """Whether he threw any of his club's last three passes, for a quarterback."""


def starts(directory, year):
    """Each week's highest projected at each position, among those who appeared."""
    season = Season(directory / f"{year}.json.gz")
    clubs, ids = nflverse_clubs(season), player_ids(directory / "players.csv")
    lines, passers = {}, defaultdict(list)
    for row in read_plays(
        directory / f"pbp-{year}.csv.gz",
        ("passer_player_id", "spread_line", "total_line"),
    ):
        week, home, away = (
            int(row["week"]),
            clubs[row["home_team"]],
            clubs[row["away_team"]],
        )
        # nflverse's spread is positive when the home club is favored.
        spread, total = float(row["spread_line"]), float(row["total_line"])
        lines[home, week], lines[away, week] = (spread, total), (-spread, total)
        attempt = row["pass_attempt"] == "1" and row["sack"] != "1"
        if attempt and row["two_point_attempt"] != "1":
            passers[clubs[row["posteam"]], week].append(
                ids.get(row["passer_player_id"])
            )
    results = {
        (pid, week): points
        for pid, week, source, points, _, raw in season.rows
        # Beyond the team's result, any stat or a game played is an appearance.
        if source == 0 and {int(k) for k in raw} - {155, 156, 157}
    }
    weeks = defaultdict(list)
    for pid, week, position, club, projected, raw in placed_lines(season):
        if (
            position in (QB, RB, WR, TE)
            and raw.keys() - {210}
            and included(year, week, club)
            and (pid, week) in results
            and (club, week) in lines
        ):
            weeks[week, position].append(
                Start(
                    100 * year + week,
                    position,
                    pid,
                    projected,
                    results[pid, week] - projected,
                    *lines[club, week],
                    pid in passers[club, week][-3:],
                )
            )
    return [
        one
        for (_, position), group in sorted(weeks.items())
        for one in sorted(group, key=lambda s: -s.projected)[: POOL[position]]
    ]


def average(group):
    weeks, misses = (np.array(v) for v in zip(*((s.week, s.miss) for s in group)))
    return f"{len(group):6} {shown(clustered(weeks, misses), digits=2)}"


def shares(directory):
    """Each player's share of his club's offensive snaps, by week."""
    with (directory / "players.csv").open(newline="") as file:
        ids = {
            r["pfr_id"]: int(r["espn_id"])
            for r in csv.DictReader(file)
            if r["pfr_id"] and r["espn_id"]
        }
    found = defaultdict(dict)
    for path in sorted(directory.glob("snaps-*.csv.gz")):
        with gzip.open(path, "rt", newline="") as file:
            for r in csv.DictReader(file):
                if r["game_type"] == "REG" and r["pfr_player_id"] in ids:
                    week = 100 * int(r["season"]) + int(r["week"])
                    found[ids[r["pfr_player_id"]]][week] = float(r["offense_pct"] or 0)
    return found


def cut_short(start, snaps):
    """Whether he played under half his usual share, and nothing where he has too few
    earlier games to say."""
    mine = snaps[start.player]
    earlier = [mine[w] for w in sorted(mine) if w < start.week and mine[w]][-RECENT:]
    if len(earlier) < 3 or start.week not in mine:
        return None
    return mine[start.week] < median(earlier) / 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    with ProcessPoolExecutor() as pool:
        seasons = pool.map(starts, [directory] * len(SEASONS), SEASONS)
        found = [one for season in seasons for one in season]
    print("Results less ESPN's projections: players, average, 95% interval by week")
    for year in SEASONS:
        print(year, average([s for s in found if s.week // 100 == year]))
    snaps = shares(directory)
    for first, last in ((2018, 2020), (2021, 2026)):
        group = [s for s in found if first <= s.week // 100 <= last]
        print(f"\n{first} to {last}", average(group))
        for name, keep in (
            ("quarterback finished", lambda s: s.position == QB and s.finished),
            ("quarterback replaced", lambda s: s.position == QB and not s.finished),
            ("favored by 7 or more", lambda s: s.favored >= 7),
            ("underdog by 7 or more", lambda s: s.favored <= -7),
            ("49 points or more expected", lambda s: s.total >= 49),
            ("under 41 points expected", lambda s: s.total < 41),
        ):
            print(f"{name:32}", average([s for s in group if keep(s)]))
        for position, name in ((RB, "backs"), (WR, "receivers"), (TE, "tight ends")):
            judged = [(s, cut_short(s, snaps)) for s in group if s.position == position]
            for label, short in (("cut short", True), ("not cut short", False)):
                kept = [s for s, was in judged if was is short]
                if kept:
                    print(f"{name + ', ' + label:32}", average(kept))


if __name__ == "__main__":
    main()
