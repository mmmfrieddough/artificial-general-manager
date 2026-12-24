"""Compare paired and all-pairs estimates against held-out game results."""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import season_games
from game_cases import archive, cases, leaders
from scorecard import ppr


def all_pairs(a, b):
    """Share of a wins over b, counting ties as half, without an n x n array."""
    ordered = np.sort(b)
    less = np.searchsorted(ordered, a, side="left")
    at_most = np.searchsorted(ordered, a, side="right")
    return (less + at_most).mean() / (2 * len(b))


def margins(model, case):
    _, _, snap, actual = case
    pairs = [(side, pid) for side, role, pid in leaders(snap) if role in ("QB", "WR1")]
    if len(pairs) != 4:
        return None

    def margin(sides):
        return sum(
            (1 - 2 * side) * ppr(sides[side].get(pid, {})) for side, pid in pairs
        )

    past = margin(snap.recorded)
    # Integer units of 0.02 points keep rounding noise from breaking ties.
    final = round(50 * (past + margin(actual.lines)))
    samples = np.array(
        [
            round(50 * (past + margin(row.lines)))
            for row in model.predict(snap, 512, 905)
        ]
    )
    return final, samples


def assess(data, players):
    ids = season_games.player_ids(players)
    model = season_games.Model(season_games.fit(data, ids))
    pending = {}
    results = {"second half": [], "five minutes": []}
    for row in archive(data, range(2022, 2026), ids, Counter()):
        for case in cases(*row):
            label = case[0]
            if label not in results:
                continue
            value = margins(model, case)
            if value is None:
                continue
            key = label, row[0][:7]
            if key not in pending:
                pending[key] = value
                continue
            first, a = pending.pop(key)
            second, b = value
            observed = (1 + np.sign(first - second)) / 2
            aligned = 0.5 + np.sign(a - b) * 0.5
            start = perf_counter()
            combined = all_pairs(a, b)
            elapsed = perf_counter() - start
            simple = aligned.reshape(8, 64).mean(axis=1)
            exact = [
                all_pairs(x, y)
                for x, y in zip(a.reshape(8, 64), b.reshape(8, 64), strict=True)
            ]
            results[label].append(
                [
                    np.var(simple, ddof=1),
                    np.var(exact, ddof=1),
                    (observed - aligned.mean()) ** 2,
                    (observed - combined) ** 2,
                    elapsed,
                ]
            )
    for label, values in results.items():
        raw, combined, paired_loss, combined_loss, cost = np.mean(values, axis=0)
        print(
            label,
            len(values),
            "SD in pp",
            100 * np.sqrt([raw, combined]),
            "variance ratio",
            combined / raw,
            "Brier",
            paired_loss,
            combined_loss,
            "combine us",
            cost * 1e6,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    args = parser.parse_args()
    assess(args.data, args.players)
