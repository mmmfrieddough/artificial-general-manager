"""Fit kickoffs, punts, blocked kicks, and how far kicks and turnovers are run back."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import pairwise
from pathlib import Path

import numpy as np
from fantasy_engine import play_by_play
from fantasy_engine.play_by_play.runbacks import REACHED
from replay import read_plays

OUT = Path(play_by_play.__file__).with_name("fit-runbacks.json")
TEXT = (
    "play_type",
    "td_team",
    "posteam",
    "defteam",
    "field_goal_result",
    "extra_point_result",
    "two_point_conv_result",
    "kickoff_returner_player_id",
    "punt_returner_player_id",
    "td_player_id",
    "receiver_player_id",
)
NUMBERS = (
    "yardline_100",
    "kick_distance",
    "return_yards",
    "yards_gained",
    "air_yards",
    "half_seconds_remaining",
    "fumble_recovery_1_yards",
    "kickoff_attempt",
    "punt_attempt",
    "two_point_attempt",
    "touchback",
    "kickoff_fair_catch",
    "punt_fair_catch",
    "punt_downed",
    "punt_out_of_bounds",
    "punt_blocked",
    "own_kickoff_recovery",
    "interception",
    "fumble",
    "fumble_lost",
    "sack",
    "touchdown",
    "safety",
    "defensive_two_point_conv",
)
DEPTHS = (5, 15, 25)
"""Where the depth of an intercepted throw changes the chance it is run back."""

CAUGHT = (0, 5)
"""Where a kickoff is caught changes how far it comes back: in the end zone, short of
the 5, or beyond it."""

KICKED = (45, 52)
"""And for a punt, how far it was kicked."""

OPEN = 40
"""Past this many yards every kickoff or punt shares one set of chances, since few
returns of any one group get there."""

PUNTED = (41, 46, 51, 56, 61, 66, 71, 81)
"""Yards to the goal where one group of punts ends and the next begins. Before the
fifth, kickers aim for a spot, so what a group shares is the yard line the ball comes
down on. From there on it is the distance kicked."""

TENTHS = np.linspace(0, 1, 11)


def season(path):
    plays = list(read_plays(path, TEXT + NUMBERS))
    columns = {k: np.array([p[k] for p in plays]) for k in TEXT}
    for k in NUMBERS:
        columns[k] = np.array([float(p[k] or "nan") for p in plays])
    clock = columns["half_seconds_remaining"]
    # Linemen who score catch nothing all season.
    columns["listed"] = np.isin(columns["td_player_id"], columns["receiver_player_id"])
    columns["took"] = np.r_[clock[:-1] - clock[1:], np.nan]
    return columns


def stops(yards, togo, scored):
    """The chance that the ball goes nowhere, then of a stop on each yard."""
    gone = np.where(scored, togo, np.minimum(yards, togo - 1)).clip(0)
    moving = gone > 0
    rates = []
    for low, high in pairwise(REACHED):
        ended = (gone > low) & (gone <= high) & ~scored
        run = (gone[moving] - low).clip(0, high - low).sum()
        rates.append(ended.sum() / max(1, run))
    return [round(float(x), 5) for x in (1 - moving.mean(), *rates)]


def by_group(name, group, yards, togo, scored):
    """`stops` for each group, with the open field taken from all of them."""
    tail = stops(yards, togo, scored)[1 + REACHED.index(OPEN) :]
    found = {}
    for i in range(3):
        mine = group == i
        near = stops(yards[mine], togo[mine], scored[mine])
        found[f"{name}_{i}"] = near[: 1 + REACHED.index(OPEN)] + tail
    return found


def duration(seconds, yards):
    """Seconds a play takes, by its yards: a line and the spread around it."""
    use = (seconds > 0) & (seconds <= 30)
    design = np.c_[np.ones(use.sum()), yards[use]]
    line, *_ = np.linalg.lstsq(design, seconds[use])
    return [
        *line.round(3).tolist(),
        round(float((seconds[use] - design @ line).std()), 3),
    ]


def tenths(values):
    return np.quantile(values, TENTHS).round(1).tolist()


def share(part, whole):
    return round(float(part.sum() / whole.sum()), 5)


def fit(seasons, kicked):
    """`seasons` are every year's plays. `kicked` are the years whose kickoffs count:
    for how often they are returned and from where, and for how far."""

    def together(years):
        return {
            k: np.concatenate([seasons[y][k] for y in years]) for k in seasons[years[0]]
        }

    def deep(g):
        kick = (
            (g["kickoff_attempt"] == 1)
            & (g["kick_distance"] >= 30)
            & (g["own_kickoff_recovery"] != 1)
        )
        returned = (
            kick
            & (g["kickoff_returner_player_id"] != "")
            & (g["touchback"] != 1)
            & (g["kickoff_fair_catch"] != 1)
        )
        return kick, returned

    latest, recent = (together(years) for years in kicked)
    kick, returned = deep(latest)
    # A kickoff is listed from the receiving side, 35 yards from scoring for a
    # kick from the 35.
    caught = 100 - latest["yardline_100"] - latest["kick_distance"]
    _, far = deep(recent)
    g = together(sorted(seasons))

    def on(k):
        return g[k] == 1

    spot = g["yardline_100"]
    yards = np.nan_to_num(g["return_yards"])
    against = on("touchdown") & (g["td_team"] == g["defteam"])
    lost = on("fumble_lost")
    punt = on("punt_attempt")
    blocked = punt & on("punt_blocked")
    clean = punt & ~blocked & ~np.isnan(g["kick_distance"])
    dead = on("touchback") | on("punt_fair_catch") | on("punt_downed")
    dead |= on("punt_out_of_bounds") | (g["punt_returner_player_id"] == "")
    fielded = clean & ~dead
    group = np.digitize(spot, PUNTED)
    punts = []
    for i in range(len(PUNTED) + 1):
        mine = clean & (group == i)
        down = g["kick_distance"] if i >= 5 else spot - g["kick_distance"]
        punts.append(
            {
                "touchback": share(mine & on("touchback"), mine),
                "returned": share(mine & fielded, mine),
                "dead": tenths(down[mine & dead & ~on("touchback")]),
                "caught": tenths(down[mine & fielded]),
            }
        )

    scrimmage = np.isin(g["play_type"], ["run", "pass"]) & ~on("two_point_attempt")
    picked = scrimmage & on("interception") & ~np.isnan(g["air_yards"])
    fumbled = scrimmage & on("fumble") & ~on("interception")
    taken = fumbled & lost
    gained = np.nan_to_num(g["yards_gained"])
    carried = np.nan_to_num(g["fumble_recovery_1_yards"])
    throw = np.digitize(np.nan_to_num(g["air_yards"]), DEPTHS)
    own = (
        fumbled
        & ~lost
        & on("touchdown")
        & (g["td_team"] == g["posteam"])
        & (gained + 0.5 < spot)
    )

    tried = g["field_goal_result"] != ""
    smothered = g["field_goal_result"] == "blocked"
    length = np.digitize(g["kick_distance"], (40, 50))
    extra = g["extra_point_result"] != ""
    stuffed = g["extra_point_result"] == "blocked"
    failed = g["two_point_conv_result"] == "failure"
    taken_back = on("defensive_two_point_conv")
    # Where the next play starts says how far back a blocked punt was recovered.
    following = np.r_[spot[1:], np.nan]
    other = np.r_[g["posteam"][1:] == g["defteam"][:-1], False]
    dropped = (100 - following - spot)[blocked & other & ~against & ~on("safety")]
    return {
        "kickoff_returned": share(returned, kick),
        "kickoff_caught": tenths(caught[returned]),
        "kickoff_lost": share(far & (recent["fumble_lost"] == 1), far),
        "punt_lost": share(fielded & lost, fielded),
        "punt_blocked": share(blocked, punt),
        "blocked_punt_scored": share(blocked & against, blocked),
        "blocked_punt_loss": [
            round(float(dropped.mean()), 2),
            round(float(dropped.std()), 2),
        ],
        "field_goal_blocked": [
            share(smothered & (length == i), tried & (length == i)) for i in range(3)
        ],
        "blocked_kick_scored": share(smothered & against, smothered),
        "extra_point_blocked": share(stuffed, extra),
        "blocked_try_returned": share(taken_back & stuffed, stuffed),
        "failed_two_returned": share(taken_back & failed, failed),
        "kept_fumble_scored": share(own, fumbled & ~lost),
        "kept_fumble_unlisted": share(own & ~g["listed"], own),
        "punts": punts,
        "stops": {
            **by_group(
                "kickoff",
                np.digitize(
                    (100 - recent["yardline_100"] - recent["kick_distance"])[far],
                    CAUGHT,
                ),
                np.nan_to_num(recent["return_yards"])[far],
                (recent["yardline_100"] + recent["kick_distance"])[far],
                ((recent["touchdown"] == 1) & (recent["td_team"] == recent["posteam"]))[
                    far
                ],
            ),
            **by_group(
                "punt",
                np.digitize(g["kick_distance"][fielded], KICKED),
                yards[fielded],
                (100 - spot + g["kick_distance"])[fielded],
                against[fielded],
            ),
            **{
                f"interception_{i}": stops(
                    yards[mine],
                    (100 - spot + g["air_yards"])[mine].clip(1, 110),
                    against[mine],
                )
                for i in range(len(DEPTHS) + 1)
                for mine in [picked & (throw == i)]
            },
            **{
                name: stops(
                    carried[mine], (100 - spot + gained)[mine].clip(1), against[mine]
                )
                for name, mine in (
                    ("fumble", taken & ~on("sack")),
                    ("sack_fumble", taken & on("sack")),
                )
            },
        },
        "seconds": {
            "kickoff": duration(recent["took"][far], recent["return_yards"][far]),
            "punt": duration(g["took"][fielded], yards[fielded]),
            "dead_punt": duration(
                g["took"][clean & dead], g["kick_distance"][clean & dead]
            ),
            "interception": duration(g["took"][picked], yards[picked]),
            "fumble": duration(g["took"][taken], carried[taken]),
        },
    }


if __name__ == "__main__":
    data = Path(sys.argv[1])
    years = range(2018, 2026)
    with ProcessPoolExecutor(4) as pool:
        plays = dict(
            zip(
                years,
                pool.map(season, [data / f"pbp-{y}.csv.gz" for y in years]),
                strict=True,
            )
        )
    early = {y: plays[y] for y in range(2018, 2022)}
    fits = {
        "2022": fit(early, ([*early], [*early])),
        # Kicks have landed in front of the returners since 2024, and a touchback
        # has come out to the 35 since 2025.
        "2026": fit(plays, ([2025], [2024, 2025])),
    }
    OUT.write_text(json.dumps(fits, indent=1) + "\n")
    print(json.dumps(fits["2026"], indent=1))
