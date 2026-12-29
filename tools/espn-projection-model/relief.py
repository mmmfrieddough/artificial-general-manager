"""Fit rates on throws in relief and the quarterback's share of designed runs."""

import sys
from itertools import groupby
from pathlib import Path

import numpy as np
from fantasy_engine.play_by_play.passer import CENTER, SCALE
from live_cases import QB, past_season
from replay import read_plays


def rates(line):
    return np.array([line.get(k, 0) for k in (1, 20, 64, 3)]) / line[0]


def examples(directory, year):
    past, _, _ = past_season(directory, year)
    mark = "quarterback replaced"
    games = {g.key: g for week in past.values() for g in week if mark in g.marks}
    plays = read_plays(directory / f"pbp-{year}.csv.gz", ("qb_scramble", "qb_kneel"))
    for key, group in groupby(plays, lambda r: r["game_id"]):
        if key not in games:
            continue
        game = games[key]
        end, _, _, side, *_ = game.states[game.marks[mark]]
        lines = game.sides[side]
        starter = max(lines, key=lambda pid: lines[pid][0])
        backup = game.passers(end)[side][-1]
        earlier = game.lines(end)[side]
        if not earlier[starter][0] or game.positions[backup] != QB:
            continue
        left = game.final[side][backup].copy()
        left.subtract(earlier[backup])
        features = None
        if left[0]:
            x = (rates(lines[starter]) - CENTER) / SCALE
            prior = game.prior_passers.get(backup)
            own = (rates(prior) - CENTER) / SCALE if prior else np.zeros(4)
            features = (
                np.stack([np.ones(4), x, np.full(4, bool(prior)), own], axis=1),
                rates(left),
                left[0],
            )
        rows = list(group)
        runs = []
        for i, a, d in game.downs:
            if i < end or a != side:
                continue
            actor = d.passer or d.sack or d.runner
            if actor != backup and game.positions.get(actor) == QB:
                break
            if (
                d.runner
                and rows[i]["qb_scramble"] != "1"
                and rows[i]["qb_kneel"] != "1"
            ):
                runs.append(d.runner == backup)
        yield features, runs


def fit(rows, size):
    x, y, w = map(np.array, zip(*rows, strict=True))
    penalty = np.diag([0] + [200] * (size - 1))
    out = []
    for k in range(4):
        a = x[:, k, :size]
        weighted = a.T * w
        out.append(np.linalg.solve(weighted @ a + penalty, weighted @ y[:, k]))
    return np.array(out)


def main(directory):
    rows = []
    runs = []
    for year in range(2018, 2026):
        for example, carries in examples(directory, year):
            if example:
                rows.append(example)
            runs.extend(carries)
        past_season.cache_clear()
        if year >= 2021:
            print(
                "Through",
                year,
                len(rows),
                len(runs),
                round(np.mean(runs), 5),
                flush=True,
            )
            print(
                fit(rows, 2).round(5).tolist(),
                fit(rows, 4).round(5).tolist(),
                flush=True,
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
