"""Fit how many offensive snaps a player misses after an injury announcement."""

import csv
import sys
from collections import defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import numpy as np
from fantasy_data.live_injuries import ANNOUNCEMENT, announced_player
from live_cases import QB, RB, TE, WR, past_season
from replay import read_plays


def waits(directory, year, names):
    past, _, _ = past_season(directory, year)
    games = {g.key: g for week in past.values() for g in week}
    plays = read_plays(directory / f"pbp-{year}.csv.gz", ("desc",))
    for key, group in groupby(plays, itemgetter("game_id")):
        if key not in games:
            continue
        game = games[key]
        rows = list(group)
        written = {
            i: {
                "text": row["desc"],
                "participants": [{"athlete": pid} for _, pid, _ in game.plays[i]],
            }
            for i, row in enumerate(rows)
        }
        for side, roster in enumerate(game.sides):
            club = rows[0]["away_team" if side else "home_team"]
            team = {pid: names[pid] for pid in roster if pid in names}
            reports = defaultdict(list)
            for i, play in written.items():
                for where, called, event in ANNOUNCEMENT.findall(play["text"]):
                    if where != club:
                        continue
                    if (pid := announced_player(called, team, written)) is not None:
                        reports[pid].append((i, event))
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
                following = next(
                    (report for report in history if report[0] > hurt), None
                )
                if down is None or (following is not None and following[0] < down):
                    continue
                # The player may have returned before the announcement, so
                # the report gives only an upper bound on snaps missed.
                latest = np.inf
                quiet = 0
                for i in range(hurt + 1, len(rows)):
                    if following == (i, "has returned"):
                        latest = quiet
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
                        yield qb, volume, quiet, True, latest
                        break
                    quiet += 1
                else:
                    yield qb, volume, quiet, False, latest


# Offensive snaps missed, where infinity is the rest of the game.
DELAYS = np.array([0, 1, 5, np.inf])


def likelihood(volume, quiet, seen):
    """How likely this many quiet snaps are under each delay, ending in a touch if one
    was seen and at the end of the game if not."""
    chance = np.minimum(0.95, volume / 64)
    return (1 - chance) ** np.maximum(0, quiet - DELAYS) * np.where(
        seen, chance * (quiet >= DELAYS), 1
    )


def fit(cases, *, announcements):
    # A player can return without another opportunity. In that case quiet
    # runs to the end of the game, even if a report confirms the return.
    volume, quiet, seen, latest = np.array(cases).T[:, :, None]
    each = likelihood(volume, quiet, seen)
    if announcements:
        each *= DELAYS <= latest
    weights = np.full(len(DELAYS), 1 / len(DELAYS))
    for _ in range(500):
        posterior = each * weights
        weights = (posterior / posterior.sum(axis=1, keepdims=True)).mean(axis=0)
    return weights


def main(directory):
    with (directory / "players.csv").open() as f:
        names = {
            int(r["espn_id"]): r["display_name"]
            for r in csv.DictReader(f)
            if r["espn_id"] and r["display_name"]
        }
    cases = defaultdict(list)
    for year in range(2018, 2026):
        for qb, *row in waits(directory, year, names):
            cases["QB" if qb else "RB, WR, TE"].append(row)
        if year not in (2021, 2024, 2025):
            continue
        print("Through", year)
        for group, rows in sorted(cases.items()):
            print(
                group, len(rows), "work only", fit(rows, announcements=False).round(5)
            )
            reports = sum(np.isfinite(row[-1]) for row in rows)
            if reports:
                print(
                    group,
                    reports,
                    "with returns",
                    fit(rows, announcements=True).round(5),
                )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
