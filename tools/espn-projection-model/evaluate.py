"""Compare joint forecasts against the same pregame and live regulation outcomes."""

import argparse
import csv
import hashlib
import importlib
import json
import math
import resource
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import islice
from pathlib import Path
from statistics import fmean
from time import perf_counter

from benchmarks import Reference, matchups
from fantasy_engine.nfl_model import Model
from game_cases import archive, cases, leaders, player_ids, replay_model
from replay import TEST, TRAIN, train
from scorecard import Distribution, Pair, Wins, correlations, measures, validate


def outcomes(predict, snapshot, players, runs, seed):
    columns = defaultdict(list)
    request = deepcopy(snapshot)
    start = perf_counter()
    iterator = iter(predict(request, runs, seed))
    elapsed = perf_counter() - start
    for index in range(runs):
        start = perf_counter()
        outcome = next(iterator, None)
        elapsed += perf_counter() - start
        if outcome is None:
            raise ValueError(f"expected {runs} draws, received {index}")
        validate(outcome, snapshot.sides)
        for key, value in measures(outcome.lines, players, outcome.drives).items():
            columns[key].append(value)
    if any(True for _ in iterator):
        raise ValueError(f"expected only {runs} draws")
    return columns, elapsed


def movement(changes, step, name, previous, current, final):
    # A useful revision should have no systematic follow-through or reversal.
    group = changes[step, name]
    delta = current - previous
    group["n"] += 1
    group["shift"] += delta
    group["absolute"] += abs(delta)
    group["squared"] += delta * delta
    group["follow"] += delta * (final - current)


def transitions(changes):
    result = defaultdict(dict)
    for (step, name), v in changes.items():
        n = v["n"]
        result[step][name] = {
            "n": n,
            "mean_change": v["shift"] / n,
            "mean_absolute_change": v["absolute"] / n,
            "rms_change": math.sqrt(v["squared"] / n),
            "change_times_remaining_error": v["follow"] / n,
        }
    return result


class Scorecard:
    def __init__(self, reference, runs, seed, trace):
        self.reference = reference
        self.runs = runs
        self.seed = seed
        self.trace = trace
        self.stats = defaultdict(lambda: defaultdict(Distribution))
        self.pairs = defaultdict(lambda: defaultdict(lambda: (Pair(), Pair())))
        self.changes = defaultdict(Counter)
        self.odds = defaultdict(Wins)
        self.events = defaultdict(lambda: defaultdict(Wins))
        self.lineups = defaultdict(dict)
        self.seconds = Counter()
        self.counts = Counter()

    def game(self, predict, fixtures):
        previous = {}
        for label, play, snap, remaining in fixtures:
            try:
                players = list(leaders(snap))
                week = snap.key.rsplit("_", 2)[0]
                draws, elapsed = outcomes(predict, snap, players, self.runs, self.seed)
                self.seconds[label] += elapsed
                self.counts[label] += 1
                truth = measures(remaining.lines, players, remaining.drives)
                projected = measures(snap.sides, players)
                earned = measures(snap.recorded, players)
                fraction = snap.state.seconds / 3600 if snap.state else 1
                for (side, name), values in draws.items():
                    target = truth[side, name]
                    mu = projected.get((side, name))
                    reference = self.reference.marginal(name, mu, fraction)
                    scaled = None if mu is None else mu * fraction
                    self.stats[label][name].add(week, target, values, scaled, reference)
                    if mu is None:
                        continue
                    past = earned[side, name]
                    current = past + fmean(values)
                    if (side, name) in previous:
                        movement(
                            self.changes,
                            label,
                            name,
                            previous[side, name],
                            current,
                            past + target,
                        )
                    previous[side, name] = current
                    if self.trace:
                        self.trace.writerow(
                            [
                                snap.key,
                                play,
                                label,
                                snap.state.seconds if snap.state else 3600,
                                side,
                                name,
                                past,
                                mu,
                                past + scaled,
                                current,
                                past + target,
                            ]
                        )
                self.joint(week, label, snap, truth, draws, projected)
                if not snap.state:
                    self.kickoff(week, snap, players, truth, projected, draws)
            except Exception as exc:
                exc.add_note(f"{snap.key} {label} play {play}")
                raise

    def joint(self, week, label, snap, truth, draws, projected):
        correlations(self.pairs[label], truth, draws)
        first = snap.offense or 0
        other = 1 - first
        for name in ("team.attempts", "team.pass_yards", "team.carries", "team.td"):
            a, b = draws[first, name], draws[other, name]
            x, y = truth[first, name], truth[other, name]
            self.stats[label][name + ".sum"].add(
                week, x + y, [i + j for i, j in zip(a, b)]
            )
            self.stats[label][name + ".difference"].add(
                week, x - y, [i - j for i, j in zip(a, b)]
            )
        # Keep the possession team's outcome separate in late, asymmetric states.
        if snap.state:
            fraction = snap.state.seconds / 3600
            for name in ("team.attempts", "team.td", "team.fg_attempts"):
                values = draws[first, name]
                y = truth[first, name]
                if name == "team.attempts":
                    self.stats[label]["offense.attempts"].add(
                        week, y, values, projected[first, name] * fraction
                    )
                else:
                    # Clock-only control places each full-game event uniformly in regulation.
                    counts = self.reference.marginal(name, projected[first, name], 1)
                    chance = fmean(1 - (1 - fraction) ** n for n in counts)
                    self.events[label][name].add(
                        week, fmean(x > 0 for x in values), int(y > 0), chance
                    )

    def kickoff(self, week, snap, players, truth, projected, draws):
        controls = dict(
            self.reference.scores(snap.key, projected, self.runs, self.seed)
        )
        for side, role, pid in players:
            key = side, role + ".ppr"
            self.lineups[week][snap.key, side, role, pid] = (
                [truth[key]],
                draws[key],
                *controls[side, role],
            )

    def report(self):
        for week, pool in self.lineups.items():
            matchups(week, pool, self.seed, self.stats["matchups"], self.odds)
        return {
            "snapshots": self.counts,
            "prediction_seconds": self.seconds,
            "distributions": {
                label: {k: v.report() for k, v in group.items()}
                for label, group in self.stats.items()
            },
            "correlations": {
                label: {
                    key: {
                        "n": obs.n,
                        "actual": obs.correlation(),
                        "forecast": pred.correlation(),
                    }
                    for key, (obs, pred) in group.items()
                }
                for label, group in self.pairs.items()
            },
            "changes": transitions(self.changes),
            "offense_any": {
                label: {name: v.report() for name, v in group.items()}
                for label, group in self.events.items()
            },
            "win_probability": {k: v.report() for k, v in self.odds.items()},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=32)
    parser.add_argument("--seed", type=int, default=3242)
    parser.add_argument("--year", type=int, action="append", choices=TEST)
    parser.add_argument("--game", help="one evaluation game ID")
    sampling = parser.add_mutually_exclusive_group()
    sampling.add_argument("--every-play", action="store_true")
    sampling.add_argument("--kickoff-only", action="store_true")
    parser.add_argument(
        "--trace", type=Path, help="write per-state mean forecasts to a new CSV"
    )
    parser.add_argument(
        "--candidate",
        default="replay",
        help="snaps, joint, replay, fixed, or an importable predictor module",
    )
    args = parser.parse_args()
    if args.runs < 2:
        parser.error("at least two draws are required")
    years = sorted(set(args.year or TEST))
    directory = args.directory
    inputs = [args.players] + [
        directory / file
        for y in [*TRAIN, *years]
        for file in (f"{y}.json.gz", f"pbp-{y}.csv.gz")
    ]
    digest = hashlib.sha256()
    for path in inputs:
        with path.open("rb") as f:
            digest.update(hashlib.file_digest(f, "sha256").digest())
    ids = player_ids(args.players)
    fitted = Counter()
    test = Counter()
    start = perf_counter()
    reference = Reference(directory, ids, fitted)
    if args.candidate in ("replay", "fixed"):
        library, strength = train(directory)
        predict = replay_model(
            library, strength if args.candidate == "replay" else None
        )
    elif args.candidate == "joint":
        from joint import fit

        predict = Model(fit(directory, ids)).predict
    else:
        predict = importlib.import_module(args.candidate).predict
    setup = perf_counter() - start
    file = args.trace.open("x", newline="") if args.trace else None
    try:
        trace = csv.writer(file) if file else None
        if trace:
            trace.writerow(
                [
                    "game",
                    "play",
                    "checkpoint",
                    "seconds",
                    "side",
                    "stat",
                    "earned",
                    "original",
                    "scaled",
                    "forecast",
                    "actual",
                ]
            )
        card = Scorecard(reference, args.runs, args.seed, trace)
        for game in archive(directory, years, ids, test, args.game):
            fixtures = cases(*game, every=args.every_play)
            card.game(predict, islice(fixtures, 1) if args.kickoff_only else fixtures)
        if not card.counts:
            parser.error("no eligible evaluation games")
        report = card.report()
    finally:
        if file:
            file.close()
    report["panel"] = {
        "years": years,
        "train": list(TRAIN),
        "fit_counts": fitted,
        "evaluation_counts": test,
        "runs": args.runs,
        "seed": args.seed,
        "every_play": args.every_play,
        "game": args.game,
        "candidate": args.candidate,
        "inputs_sha256": digest.hexdigest(),
    }
    if args.kickoff_only:
        report["panel"]["kickoff_only"] = True
    report["setup_seconds"] = setup
    report["evaluation_seconds"] = perf_counter() - start - setup
    report["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    json.dump(report, sys.stdout, allow_nan=False, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()
