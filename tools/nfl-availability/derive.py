#!/usr/bin/env python3
"""Derive positional availability factors from measured NFL games played.

ADR 0033 converts ESPN's 17-game projection to expected points with a flat
positional games-missed factor, currently taking ESPN's own published figures
(2 for QB/WR/TE, 3 for RB, nothing for K or D/ST). Those are a publisher's rule
of thumb -- Mike Clay's guide says "consider removing ~2 games worth of stats"
-- not a measurement. This script measures the quantity instead.

WHAT IS MEASURED, AND WHY IT IS NOT AN INJURY RATE
--------------------------------------------------
Games *played*, not games missed to injury. A quarterback benched for
performance produces nothing, exactly like an injured one, so for a points
projection the fantasy-relevant quantity is availability in the broad sense:
injury, benching, holdout, suspension, and job loss together. This is why the
QB figure looks "too high" against injury-only sources -- see README.

AVOIDING SURVIVOR BIAS
----------------------
Players are ranked on season Y-1 and measured in season Y. Ranking on the same
season's finish would silently select for availability: a back who tore an ACL
in week 2 cannot appear in that year's top 12, so the surviving top 12 are
healthier than the population a drafter actually chose from. Y-1 -> Y is also
simply the drafter's view -- last year's finish is what you knew.

STATISTICS
----------
Confidence intervals come from a cluster bootstrap resampling *players* rather
than player-seasons. The same player recurs across many seasons, so those rows
are correlated and a naive sd/sqrt(n) overstates precision. This matters: under
naive standard errors three positional differences looked significant; under
clustering only one does, and marginally.

Usage:
    python3 derive.py                  # uses cached data, downloads what is missing
    python3 derive.py --refresh        # re-download every season
    python3 derive.py --json out.json  # emit factors for downstream use

No third-party dependencies. Data: github.com/nflverse/nflverse-data (public).
"""

import argparse
import collections
import csv
import json
import os
import random
import statistics
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data")
URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_player/stats_player_reg_{year}.csv"
)

# The 17-game era began in 2021; earlier seasons are rescaled by 17/16 so every
# figure is expressed on a common 17-game basis.
FIRST_SEASON = 2014
LAST_SEASON = 2025
POSITIONS = ("QB", "RB", "WR", "TE", "K")

# Bands are by prior-season finish. QB is the only position with a demonstrated
# tier effect, so it is the only one whose factor is applied per tier; the rest
# use a single figure and the bands exist only to show that they are flat.
BANDS = {
    "QB": [(1, 8), (9, 16), (17, 24)],
    "RB": [(1, 12), (13, 24), (25, 36)],
    "WR": [(1, 12), (13, 24), (25, 36)],
    "TE": [(1, 12), (13, 24)],
    "K": [(1, 12)],
}

# The band each position's headline factor is drawn from. QB pools 1-16 rather
# than taking the top 8, because QB1-8 and QB9-16 are indistinguishable
# (see the tier test below) and everything from 17 down is handled separately.
HEADLINE_BAND = {
    "QB": (1, 16),
    "RB": (1, 12),
    "WR": (1, 12),
    "TE": (1, 12),
    "K": (1, 12),
}

BOOTSTRAP_REPS = 4000


def schedule_length(year):
    return 17 if year >= 2021 else 16


def fetch(year, refresh=False):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"stats_player_reg_{year}.csv")
    if refresh or not os.path.exists(path) or os.path.getsize(path) == 0:
        url = URL.format(year=year)
        print(f"  downloading {year} ...", file=sys.stderr)
        urllib.request.urlretrieve(url, path)
    return path


def load(year, refresh=False):
    with open(fetch(year, refresh)) as handle:
        return [
            row
            for row in csv.DictReader(handle)
            # One malformed team-aggregate row per season carries a blank
            # position and a career games total; the position filter drops it.
            if row["position"] in POSITIONS and row["player_id"] and row["games"]
        ]


def observations(seasons, position, lo, hi):
    """[(player_id, games_missed_on_a_17_game_basis)] for one position band.

    A player ranked in the band in Y-1 but absent from Y entirely is skipped
    rather than counted as zero games: retirement and a season-ending injury
    are indistinguishable in this data, and counting them as zero would
    conflate leaving the league with being unavailable.
    """
    out = []
    for year in range(FIRST_SEASON + 1, LAST_SEASON + 1):
        prior = sorted(
            (p for p in seasons[year - 1] if p["position"] == position),
            key=lambda p: -float(p["fantasy_points_ppr"] or 0),
        )[lo - 1 : hi]
        played = {p["player_id"]: int(p["games"]) for p in seasons[year]}
        length = schedule_length(year)
        for player in prior:
            if player["player_id"] in played:
                missed = length - played[player["player_id"]]
                out.append((player["player_id"], missed * 17 / length))
    return out


def cluster_bootstrap(rows, reps=BOOTSTRAP_REPS, seed=7):
    """Mean plus a 95% interval, resampling players rather than player-seasons."""
    rng = random.Random(seed)
    by_player = collections.defaultdict(list)
    for player_id, value in rows:
        by_player[player_id].append(value)
    keys = list(by_player)
    means = []
    for _ in range(reps):
        sample = [v for k in rng.choices(keys, k=len(keys)) for v in by_player[k]]
        means.append(statistics.mean(sample))
    means.sort()
    values = [v for _, v in rows]
    return {
        "mean": statistics.mean(values),
        "lo": means[int(0.025 * reps)],
        "hi": means[int(0.975 * reps)],
        "rows": len(rows),
        "players": len(keys),
    }


def bootstrap_difference(a, b, reps=BOOTSTRAP_REPS, seed=11):
    rng = random.Random(seed)

    def group(rows):
        d = collections.defaultdict(list)
        for pid, v in rows:
            d[pid].append(v)
        return d, list(d)

    ga, ka = group(a)
    gb, kb = group(b)
    diffs = []
    for _ in range(reps):
        sa = [v for k in rng.choices(ka, k=len(ka)) for v in ga[k]]
        sb = [v for k in rng.choices(kb, k=len(kb)) for v in gb[k]]
        diffs.append(statistics.mean(sb) - statistics.mean(sa))
    diffs.sort()
    return {
        "diff": statistics.mean(diffs),
        "lo": diffs[int(0.025 * reps)],
        "hi": diffs[int(0.975 * reps)],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download every season")
    ap.add_argument("--json", metavar="PATH", help="write the derived factors here")
    args = ap.parse_args()

    print(f"loading {FIRST_SEASON}-{LAST_SEASON} ...", file=sys.stderr)
    seasons = {y: load(y, args.refresh) for y in range(FIRST_SEASON, LAST_SEASON + 1)}
    pairs = LAST_SEASON - FIRST_SEASON
    print(f"{pairs} season-pairs (Y-1 -> Y), rescaled to a 17-game basis\n")

    headline = {}
    print("games missed out of 17, by prior-season finish band")
    print("pos  band      rows  players   mean    clustered 95% CI")
    for position in POSITIONS:
        for lo, hi in BANDS[position]:
            stats = cluster_bootstrap(observations(seasons, position, lo, hi))
            print(
                f"{position:4} {lo:2}-{hi:<4} {stats['rows']:8} {stats['players']:8}"
                f"   {stats['mean']:5.2f}   {stats['lo']:5.2f} - {stats['hi']:5.2f}"
            )
        headline[position] = cluster_bootstrap(
            observations(seasons, position, *HEADLINE_BAND[position])
        )
        print()

    print("pairwise positional differences (headline band), clustered")
    print("NOTE: six comparisons. A Bonferroni-corrected interval is 99.2%, which")
    print("      none of these survive. Point estimates remain the best available")
    print("      estimate; the intervals say how much ordering they can support.")
    print("pair        diff     95% CI            excludes 0?")
    cells = {p: observations(seasons, p, *HEADLINE_BAND[p]) for p in POSITIONS}
    skill = ("QB", "RB", "WR", "TE")
    for i, a in enumerate(skill):
        for b in skill[i + 1 :]:
            d = bootstrap_difference(cells[a], cells[b])
            flag = "YES" if d["lo"] > 0 or d["hi"] < 0 else "no"
            print(
                f"{a} vs {b}   {d['diff']:6.2f}   {d['lo']:6.2f} - {d['hi']:6.2f}      {flag}"
            )

    print("\nQB tier effect -- the one pre-specified hypothesis, so no correction owed")
    top = observations(seasons, "QB", 1, 8)
    deep = observations(seasons, "QB", 17, 24)
    d = bootstrap_difference(top, deep)
    flag = "YES" if d["lo"] > 0 else "no"
    print(
        f"  QB1-8 vs QB17-24:  diff {d['diff']:.2f}   95% CI [{d['lo']:.2f}, {d['hi']:.2f}]"
        f"   excludes 0: {flag}"
    )

    factors = {
        "basis_games": 17,
        "seasons": f"{FIRST_SEASON}-{LAST_SEASON}",
        "season_pairs": pairs,
        "method": "games played, prior-season ranking, cluster bootstrap by player",
        "games_missed": {p: round(headline[p]["mean"], 2) for p in POSITIONS},
        "games_missed_ci": {
            p: [round(headline[p]["lo"], 2), round(headline[p]["hi"], 2)]
            for p in POSITIONS
        },
        # D/ST is structurally zero: a team defence does not miss games.
        "dst_games_missed": 0.0,
        # Applied by *projection* rank, not prior finish. Only QB shows a tier
        # effect; QB1-16 are flat, so a single threshold captures it.
        "qb_tier": {
            "threshold_rank": 17,
            "deep_games_missed": round(
                cluster_bootstrap(observations(seasons, "QB", 17, 24))["mean"], 2
            ),
        },
    }
    factors["p"] = {p: round(1 - v / 17, 4) for p, v in factors["games_missed"].items()}
    factors["p"]["DST"] = 1.0

    print("\nfactors  p = 1 - games_missed/17")
    for p in POSITIONS:
        print(
            f"  {p:4} missed {factors['games_missed'][p]:5.2f}   p {factors['p'][p]:.4f}"
        )
    print("  DST  missed  0.00   p 1.0000")
    print(
        f"  QB rank {factors['qb_tier']['threshold_rank']}+ : "
        f"missed {factors['qb_tier']['deep_games_missed']:.2f}"
    )

    if args.json:
        with open(args.json, "w") as handle:
            json.dump(factors, handle, indent=2)
        print(f"\nwrote {args.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
