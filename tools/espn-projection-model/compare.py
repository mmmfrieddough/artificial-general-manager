"""Compare two evaluation reports on a common panel, one loss per CSV row."""

import argparse
import csv
import json
import sys
from pathlib import Path

from scorecard import gain


def losses(report):
    for label, group in report["distributions"].items():
        for name, values in group.items():
            yield (label, name, "crps"), values
    for label, group in report["offense_any"].items():
        for name, values in group.items():
            yield (label, "offense.any_" + name.split(".")[1], "brier"), values
    for name, values in report["win_probability"].items():
        yield ("matchups", "win." + name, "brier"), values


def compare(reference, candidate):
    a, b = reference["panel"].copy(), candidate["panel"].copy()
    a.pop("candidate")
    b.pop("candidate")
    before, after = dict(losses(reference)), dict(losses(candidate))
    if (
        a != b
        or reference["snapshots"] != candidate["snapshots"]
        or before.keys() != after.keys()
    ):
        raise ValueError(
            "reports do not cover the same inputs, settings and checkpoints"
        )
    for key, old in before.items():
        new = after[key]
        metric = key[-1]
        weekly = f"weekly_{metric}_sum"
        if old["n"] != new["n"] or old[weekly].keys() != new[weekly].keys():
            raise ValueError(f"sample changed for {key}")
        delta = gain(
            {week: (loss, new[weekly][week]) for week, loss in old[weekly].items()}
        )
        yield (
            *key,
            old["n"],
            old[metric],
            new[metric],
            delta.get("gain_pct"),
            *delta.get("gain_interval", [None, None]),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    rows = list(
        compare(
            json.loads(args.reference.read_text()),
            json.loads(args.candidate.read_text()),
        )
    )
    writer = csv.writer(sys.stdout)
    writer.writerow(
        [
            "checkpoint",
            "stat",
            "loss",
            "n",
            "reference",
            "candidate",
            "gain_pct",
            "low",
            "high",
        ]
    )
    writer.writerows(rows)


if __name__ == "__main__":
    main()
