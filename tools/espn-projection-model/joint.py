"""Fit the joint NFL game model offline and write the file a release ships."""

import argparse
import json
import lzma
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, linear_regression, stdev

import fantasy_engine
from fantasy_engine.nfl_model import (
    FORMAT,
    RECEIVER,
    RUNNER,
    STATS,
    Balance,
    Kicks,
    band,
    box,
    group,
    solve,
    swap_sides,
    totals,
)
from game_cases import archive, player_ids
from replay import TRAIN


def balance(projected, actual):
    # Pool both orientations so the same calibration applies to either side.
    def pool(matrix):
        return [row[i : i + len(STATS)] for row in matrix for i in (0, len(STATS))]

    inputs = pool(projected)
    observed = pool(actual)
    fit = []
    for x, y in zip(zip(*inputs), zip(*observed)):
        slope = linear_regression(x, y).slope if min(x) != max(x) else 0.0
        fit.append((fmean(x), fmean(y), max(stdev(y), 0.01), max(0, min(1, slope))))
    result = Balance(fit * 2, [], [])
    residuals = []
    outcomes = []
    for projection, row in zip(projected, actual):
        z = [(v - m) / sd for v, (_, m, sd, _) in zip(row, result.fit)]
        outcomes.extend((z, swap_sides(z)))
        error = [a - b for a, b in zip(z, result.shift(projection))]
        residuals.extend((error, swap_sides(error)))
    result.cov = covariance(residuals)
    unconditional = covariance(outcomes)
    # The log density ratio has a quadratic penalty we can precompute
    # per path and a linear term that depends on the requested matchup.
    for i in range(len(result.fit)):
        unit = [float(i == j) for j in range(len(result.fit))]
        result.penalty.append(
            [a - b for a, b in zip(solve(result.cov, unit), solve(unconditional, unit))]
        )
    return result


def covariance(residuals):
    # The diagonal ridge stabilizes the inverse for correlated stats.
    cols = list(zip(*residuals))
    return [
        [
            sum(a * b for a, b in zip(x, y)) / len(x) + 0.12 * (i == j)
            for i, x in enumerate(cols)
        ]
        for j, y in enumerate(cols)
    ]


def kicks(results):
    # Fit across all kicks since nearby game states may contain only makes.
    curve = Kicks()
    for _ in range(10):
        aa, ab, bb, ga, gb = 1e-5, 0.0, 1e-5, 0.0, 0.0
        for yards, made in results:
            x = yards - 40
            p = curve.chance(yards)
            v = p * (1 - p)
            aa += v
            ab += x * v
            bb += x * x * v
            ga += made - p
            gb += x * (made - p)
        da, db = solve([[aa, ab], [ab, bb]], [ga, gb])
        curve.intercept += da
        curve.slope += db
    return curve


class Touches:
    """Count the gains and unprojected players behind each target and carry."""

    def __init__(self):
        self.counts = defaultdict(Counter)
        self.unlisted = Counter()
        self.total = Counter()

    def observe(self, role, yards, pos, line):
        bucket = band(role, yards)
        self.counts[role, None][bucket] += 1
        self.counts[role, group(pos, line, role)][bucket] += 1

    def play(self, credits, sides, positions):
        for side, pid, stats in credits:
            line = sides[side].get(pid)
            values = dict(stats)
            for stat in (23, 58):
                if stat in values:
                    self.total[stat] += 1
                    if not line or line[stat] <= 0:
                        self.unlisted[stat] += 1
            if line and (53 in values or 23 in values):
                role = RECEIVER if 53 in values else RUNNER
                self.observe(
                    role, values[42 if role == RECEIVER else 24], positions[pid], line
                )

    def data(self, kneels):
        return {
            "counts": [
                [role, kind, list(counts.items())]
                for (role, kind), counts in self.counts.items()
            ],
            "unlisted": [
                [stat, self.unlisted[stat] / max(1, self.total[stat])]
                for stat in (23, 58)
            ],
            "kneels": kneels,
        }


def passer_changes(entries):
    """Where each side first went from one regular passer to another."""
    attempts = [Counter(), Counter()]
    for _, credits in entries:
        for side, pid, stats in credits:
            attempts[side][pid] += sum(k == 0 for k, _ in stats)
    changes = [None, None]
    last = [None, None]
    for i, (_, credits) in enumerate(entries):
        for side, pid, stats in credits:
            if any(k == 0 for k, _ in stats) and attempts[side][pid] >= 3:
                if changes[side] is None and last[side] not in (None, pid):
                    changes[side] = i
                last[side] = pid
    return changes


def fit(directory, ids):
    """What `Model` draws from, holding no player's identity or projection."""
    touches = Touches()
    projected, actual, results, games = [], [], [], []
    credit_ids, play_ids = {}, {}
    kneels = 0
    for key, sides, positions, rows, (entries, states) in archive(
        directory, TRAIN, ids, Counter()
    ):
        kneeled = [i for i, row in enumerate(rows) if row["qb_kneel"] == "1"]
        kneels += len(kneeled)
        final = Counter(), Counter()
        for i, (_, credits) in enumerate(entries):
            for side, _, stats in credits:
                for stat, count in stats:
                    final[side][stat] += count
            if i not in kneeled:
                touches.play(credits, sides, positions)
        projected.append(box(map(totals, sides)))
        actual.append(box(final))
        attempts = [
            (i, int(row["kick_distance"]), int(row["field_goal_result"] == "made"))
            for i, row in enumerate(rows[: len(entries)])
            if row["field_goal_result"]
        ]
        # The kick fit sums floats, so the order of its rows is part of the result.
        results.extend((yards, made) for _, yards, made in reversed(attempts))
        plays = []
        for play, _ in entries:
            credit = credit_ids.setdefault(play.credits, len(credit_ids))
            item = int(play.side), int(play.starts_drive), credit
            plays.append(play_ids.setdefault(item, len(play_ids)))
        games.append(
            {
                "key": key,
                "plays": plays,
                "spots": [int(row["yardline_100"] or 0) for row in rows],
                "clock": [int(row["game_seconds_remaining"] or 0) for row in rows],
                "kneels": kneeled,
                "blowout": [
                    i
                    for i, row in enumerate(rows)
                    if row["qtr"] == "4"
                    and abs(int(row["score_differential"] or 0)) >= 17
                ],
                "changes": passer_changes(entries),
                "kicks": [[i, yards] for i, yards, _ in attempts],
                "downs": [
                    [
                        sample.start,
                        game.state.margin,
                        game.state.down,
                        game.state.distance,
                        game.state.own_timeouts,
                        game.state.other_timeouts,
                    ]
                    for game, sample in states
                ],
            }
        )
    if not games:
        raise ValueError("No eligible training games")
    curve = kicks(results)
    return {
        "format": FORMAT,
        "gains": touches.data(kneels / (2 * len(games))),
        "kicks": [curve.intercept, curve.slope],
        "balance": vars(balance(projected, actual)),
        "credits": list(credit_ids),
        "plays": list(play_ids),
        "games": games,
    }


def pack(data):
    return lzma.compress(json.dumps(data, separators=(",", ":")).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(fantasy_engine.__file__).with_name("nfl_model.json.xz"),
        help="where to write, by default the file the engine package ships",
    )
    args = parser.parse_args()
    packed = pack(fit(args.directory, player_ids(args.players)))
    args.output.write_bytes(packed)
    print(args.output, len(packed), "bytes")


if __name__ == "__main__":
    main()
