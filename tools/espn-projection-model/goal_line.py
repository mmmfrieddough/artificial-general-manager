"""Fit how plays change near the offense's own goal line, on top of the game model's
chances for the same down, distance, and score."""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from fantasy_engine.play_by_play.parameters import features, parameters
from replay import read_plays

NUMBERS = (
    "yardline_100",
    "qtr",
    "down",
    "ydstogo",
    "half_seconds_remaining",
    "score_differential",
    "yards_gained",
    "air_yards",
    "sack",
    "qb_scramble",
    "qb_kneel",
    "qb_spike",
    "two_point_attempt",
    "complete_pass",
    "interception",
    "safety",
    "penalty",
    "punt_attempt",
)
TEXT = ("play_type", "penalty_team", "posteam")
STRATEGY = 704 + 768 + 198
"""Where the clock fit holds what shifts the run, scramble, and interception odds."""


def season(path):
    """Plays from a team's own 20 or closer to its goal line."""
    plays = [
        p
        for p in read_plays(path, TEXT + NUMBERS)
        if p["down"] and float(p["yardline_100"] or 0) >= 80
    ]
    columns = {k: np.array([p[k] for p in plays]) for k in TEXT}
    return columns | {
        k: np.array([float(p[k] or "nan") for p in plays]) for k in NUMBERS
    }


def logit(p):
    p = p.clip(1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def nearness(g):
    return np.exp((g["yardline_100"] - 100) / 5)


def ordinary(g, fit):
    """The model's own row of chances for each play, and its odds of a run."""
    table = fit["levels"][: 144 * 490].reshape(144, 490)
    down, togo = g["down"].astype(int), g["ydstogo"]
    distance = (togo[:, None] > [1, 2, 4, 7, 10]).sum(1)
    row = table[(np.minimum(down, 3) - 1) * 48 + 8 * distance + 7]
    clock, second = g["half_seconds_remaining"], g["qtr"] > 2
    lead = (g["score_differential"] / 14).clip(-1.5, 1.5)
    never = np.zeros(len(down))
    # The order strategy() in native/snaps/normal.hpp uses.
    x = np.c_[
        never + 1,
        down == 1,
        down == 2,
        down == 3,
        togo == 1,
        togo >= 7,
        lead,
        second,
        second * lead,
        never,
        never + 1,
        never,
        second * 600 / (clock + 300) * lead,
        second * (down == 1),
        second * (down == 2),
        (down == 4) & (togo == 1),
        togo == 10,
        down == 4,
        300 / (clock + 100),
        second * 300 / (clock + 100),
    ]
    run = logit(row[:, 0]) + x @ fit["clock"][STRATEGY : STRATEGY + 20]
    return row, run + 0.032 * ~second


def strongest(likelihood):
    """The shift that makes the plays likeliest, held slightly toward none."""
    shifts = np.linspace(-4, 4, 801)
    return float(shifts[np.argmax([likelihood(w) - w * w / 2 for w in shifts])])


def chance(happened, odds, near):
    def likelihood(w):
        shifted = odds + w * near
        return -np.logaddexp(0, np.where(happened, -shifted, shifted)).sum()

    return strongest(likelihood)


def backed_up(seasons, year):
    fit, _ = parameters(year)
    g = {k: np.concatenate([s[k] for s in seasons]) for k in seasons[0]}

    def on(k):
        return g[k] == 1

    def only(keep):
        return {k: v[keep] for k, v in g.items()}

    # Inside two minutes the clock decides what a team calls.
    plays = only(
        np.isin(g["play_type"], ["run", "pass"])
        & ~(on("two_point_attempt") | on("qb_kneel") | on("qb_spike"))
        & (g["half_seconds_remaining"] > 120)
        & (g["qtr"] <= 4)
    )
    near = nearness(plays)
    own = (100 - plays["yardline_100"]).astype(int)
    row, run_odds = ordinary(plays, fit)
    sack, scramble = plays["sack"] == 1, plays["qb_scramble"] == 1
    run = (plays["play_type"] == "run") & ~scramble
    thrown = ~(run | sack | scramble | np.isnan(plays["air_yards"]))
    safety = plays["safety"] == 1
    # The model calls the last five minutes of a half from a separate fit.
    early = plays["half_seconds_remaining"] > 300

    def behind(kind):
        # Entry 20 - n of a play's yards is the chance that it loses at least n.
        return logit(row[np.arange(len(own)), 6 + 121 * kind + 20 - own])

    caught = thrown & (plays["interception"] != 1)
    target = features(
        plays["down"][caught],
        plays["ydstogo"][caught].clip(1, 20),
        plays["yardline_100"][caught],
        plays["air_yards"][caught].clip(-15, 65),
    )
    penalties = only(
        on("penalty") & (g["penalty_team"] == g["posteam"]) & ~on("punt_attempt")
    )
    return [
        chance(run[early], run_odds[early], near[early]),
        chance(sack[~run], logit(row[~run, 4]), near[~run]),
        chance(
            plays["complete_pass"][caught] == 1,
            target @ fit["conditional"][1],
            near[caught],
        ),
        chance(safety[run], behind(0)[run], near[run]),
        chance(safety[sack], behind(2)[sack], own[sack]),
        float((penalties["safety"] == 1).sum() / nearness(penalties).sum()),
    ]


if __name__ == "__main__":
    years = range(2018, 2026)
    paths = [Path(sys.argv[1]) / f"pbp-{year}.csv.gz" for year in years]
    with ProcessPoolExecutor(4) as pool:
        plays = list(pool.map(season, paths))
        jobs = [plays[:4], plays]
        for year, found in zip((2022, 2026), map(backed_up, jobs, (2022, 2026))):
            print(year, [round(x, 3) for x in found])
