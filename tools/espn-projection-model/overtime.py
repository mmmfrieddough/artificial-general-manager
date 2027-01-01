"""Fit when teams kick and run in overtime once the next score wins."""

import sys
from itertools import groupby
from pathlib import Path

import numpy as np
from fantasy_engine.play_by_play.parameters import expit
from replay import read_plays

FIELDS = ("play_type", "quarter_seconds_remaining")
CHOICES = ("run", "pass", "qb_kneel", "field_goal")
SEASONS = range(2018, 2026)


def sudden_death(path):
    """Snaps of overtime with the score level after the first possession, each as its
    down, yards to goal, seconds left, and play type."""
    plays = (r for r in read_plays(path, FIELDS) if r["qtr"] == "5" and r["down"])
    for _, rows in groupby(plays, lambda r: r["game_id"]):
        first = None
        for row in rows:
            first = first or row["fixed_drive"]
            level = row["score_differential"] == "0"
            if level and row["fixed_drive"] != first and row["play_type"] in CHOICES:
                yield (
                    int(row["down"]),
                    int(row["yardline_100"]),
                    int(row["quarter_seconds_remaining"]),
                    row["play_type"],
                )


def fit(x, y):
    ridge = np.diag([0.0, 1.0, 1.0])
    beta = np.zeros(3)
    for _ in range(30):
        chance = expit(x @ beta)
        hessian = (x.T * (chance * (1 - chance))) @ x + ridge
        beta += np.linalg.solve(hessian, x.T @ (y - chance) - ridge @ beta)
    return beta


def main(directory):
    snaps = []
    for year in SEASONS:
        snaps += sudden_death(directory / f"pbp-{year}.csv.gz")
        if year not in (2021, 2025):
            continue
        early = [s for s in snaps if s[0] < 4 and s[1] <= 35]
        # In the last 20 seconds the clock decides when to kick.
        near = [s for s in early if s[2] > 20]
        ending = [s[3] for s in early if s[2] <= 20]
        calls = [s for s in near if s[3] in ("run", "pass")]
        kick, run = (
            fit(
                np.array([[1, d - 2, (f - 25) / 10] for d, f, *_ in kept], float),
                np.array([kind == target for *_, kind in kept], float),
            ).round(3)
            for kept, target in ((near, "field_goal"), (calls, "run"))
        )
        late = (ending.count("field_goal") + 1) / (len(ending) + 2)
        print(
            f"Through {year}: kick {kick} of {len(near)}, run {run} of {len(calls)},"
            f" kick in the last 20 seconds {late:.3f} of {len(ending)}"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
