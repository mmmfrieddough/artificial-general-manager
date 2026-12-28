"""Fit how many offensive snaps a player misses after an injury announcement."""

import csv
import re
import sys
from collections import defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import numpy as np
from live_cases import QB, RB, TE, WR, past_season
from replay import TRAIN, read_plays


def waits(directory, year, names):
    past, _, _ = past_season(directory, year)
    games = {g.key: g for week in past.values() for g in week}
    plays = read_plays(directory / f"pbp-{year}.csv.gz", ("desc",))
    for key, group in groupby(plays, itemgetter("game_id")):
        if key not in games:
            continue
        game = games[key]
        rows = list(group)
        for side, roster in enumerate(game.sides):
            club = rows[0]["away_team" if side else "home_team"]
            labels = defaultdict(list)
            for pid in roster:
                if pid in names:
                    labels[names[pid]].append(pid)
            reports = defaultdict(list)
            for i, row in enumerate(rows):
                for name, event in re.findall(
                    rf"\b{club}-\d+-(\S+) (was injured|has returned)", row["desc"]
                ):
                    if len(labels[name]) == 1:
                        reports[labels[name][0]].append((i, event))
            for pid, history in reports.items():
                if game.positions[pid] not in (QB, RB, WR, TE):
                    continue
                qb = game.positions[pid] == QB
                stats = (0, 23, 64) if qb else (23, 58)
                volume = sum(roster[pid][k] for k in stats)
                if volume < 2:
                    continue
                hurt = next((i for i, event in history if event == "was injured"), None)
                if hurt is None:
                    continue
                # The delay matters only if the offense faces another down
                # before the next report.
                down = next(
                    (s[0] for s in game.states if s[0] > hurt and s[3] == side), None
                )
                if down is None or any(hurt < i < down for i, _ in history):
                    continue
                quiet = 0
                for i in range(hurt + 1, len(rows)):
                    row = rows[i]
                    if (
                        row["posteam"] != club
                        or row["two_point_attempt"] == "1"
                        or "1" not in (row["pass_attempt"], row["rush_attempt"])
                    ):
                        continue
                    if any(
                        player == pid and set(dict(line)).intersection(stats)
                        for _, player, line in game.plays[i]
                    ):
                        yield qb, volume, quiet, True
                        break
                    quiet += 1
                else:
                    yield qb, volume, quiet, False


def fit(cases):
    # A player can be back without getting the ball. If he never touches it
    # again, all we know is that he went quiet through the end of the game.
    volume, quiet, seen = np.array(cases).T[:, :, None]
    chance = np.minimum(0.95, volume / 64)
    delays = np.array([0, 1, 5, np.inf])
    likelihood = (1 - chance) ** np.maximum(0, quiet - delays)
    likelihood *= np.where(seen, chance * (quiet >= delays), 1)
    weights = np.full(len(delays), 1 / len(delays))
    for _ in range(500):
        posterior = likelihood * weights
        weights = (posterior / posterior.sum(axis=1, keepdims=True)).mean(axis=0)
    return weights


def main(directory):
    with (directory / "players.csv").open() as f:
        names = {
            int(r["espn_id"]): r["short_name"]
            for r in csv.DictReader(f)
            if r["espn_id"] and r["short_name"]
        }
    cases = defaultdict(list)
    for year in TRAIN:
        for qb, volume, quiet, seen in waits(directory, year, names):
            cases["QB" if qb else "RB, WR, TE"].append((volume, quiet, seen))
    for group, rows in sorted(cases.items()):
        print(group, len(rows), fit(rows).round(4))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
