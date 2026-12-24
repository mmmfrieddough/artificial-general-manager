"""Compare full season replays with replaying only changed paths."""

import argparse
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import numpy as np
from fantasy_engine.game_season import ScoredBatch, _play, compare_scores
from fantasy_engine.season_odds import _Simulation
from fantasy_state.game_season import game_plan
from replay_bank import SIZE, read
from replay_fixture import fixture, lineups, moves
from season_games import slates

TEAM = 1


def outcomes(scores):
    simulation = _Simulation(scores.season, seed=scores.seed)
    return np.fromiter(
        (row.champion for row in _play(scores, simulation)),
        dtype=int,
        count=len(scores.runs),
    )


def changed(scored, plan, baseline, base, original):
    """Assume one week per matchup period and changes only to TEAM's roster.

    Seeding coins depend on the original run number, even after filtering.
    """
    weeks = [
        replace(w, rosters={TEAM: w.rosters[TEAM]})
        for w, old in zip(plan.weeks, baseline.weeks, strict=True)
        if w.rosters[TEAM] != old.rosters[TEAM]
    ]
    updated = scored.replay(replace(plan, weeks=weeks))
    mask = np.zeros(len(base.runs), dtype=bool)
    for key, points in updated.points.items():
        mask |= points != base.points[key]
    result = original.copy()
    if mask.any():
        subset = replace(
            updated,
            runs=np.asarray(base.runs)[mask],
            points={k: v[mask] for k, v in (base.points | updated.points).items()},
        )
        result[mask] = outcomes(subset)
    return result, mask.sum()


def report(win):
    delta = win[:, 1:] - win[:, [0]]
    print("title %", win.mean(axis=0) * 100)
    print("gaps pp", delta.mean(axis=0) * 100)
    print("paired errors pp", delta.std(axis=0, ddof=1) * 100 / len(win) ** 0.5)


def benchmark(data, root):
    _, games = slates(data)
    reads, keys = fixture(games)
    start = perf_counter()
    plans = [game_plan(reads, m) for m in moves(reads, TEAM)]
    print("plan seconds", perf_counter() - start)
    fixed = [game_plan(reads, m) for m in lineups(reads, TEAM)]
    lineup_results = []
    costs = Counter()
    results = []
    counts = np.zeros(len(plans) - 1)
    for offset in range(0, 120000, SIZE):
        before = perf_counter()
        bank = read(root, offset, keys)
        ready = perf_counter()
        scored = ScoredBatch(bank, plans[0].rules)
        loaded = perf_counter()
        base = scored.replay(plans[0])
        seated = perf_counter()
        original = outcomes(base)
        costs.update(
            read=ready - before,
            score=loaded - ready,
            seat=seated - loaded,
            settle=perf_counter() - seated,
        )
        bundle = [original]
        for i, plan in enumerate(plans[1:]):
            start = perf_counter()
            fast, count = changed(scored, plan, plans[0], base, original)
            costs["selective"] += perf_counter() - start
            counts[i] += count
            start = perf_counter()
            other = scored.replay(plan)
            selected = perf_counter()
            direct = outcomes(other)
            costs.update(
                full_seat=selected - start, full_settle=perf_counter() - selected
            )
            np.testing.assert_array_equal(fast, direct)
            bundle.append(direct)
            if i == 0:
                start = perf_counter()
                pair = compare_scores(base, other)
                costs["pair"] += perf_counter() - start
                assert pair.first[0].title == (original == TEAM).mean()
                assert pair.second[0].title == (direct == TEAM).mean()
        start = perf_counter()
        left = scored.replay(fixed[0])
        first = outcomes(left)
        before = perf_counter()
        right = scored.replay(fixed[1])
        second = outcomes(right)
        selected = perf_counter()
        alternate, count = changed(scored, fixed[1], fixed[0], left, first)
        costs.update(
            fixed_base=before - start,
            fixed_full=selected - before,
            fixed_selective=perf_counter() - selected,
            fixed_count=count,
        )
        np.testing.assert_array_equal(alternate, second)
        lineup_results.append((np.column_stack([first, second]) == TEAM).astype(float))
        results.append((np.column_stack(bundle) == TEAM).astype(float))
        print(offset + SIZE, {k: round(v, 3) for k, v in costs.items()}, flush=True)
        if offset + SIZE in (10000, 100000):
            print("replayed", counts)
            report(np.vstack(results))
            print("fixed flex")
            report(np.vstack(lineup_results))
    search = np.vstack(results[:20])
    audit = np.vstack(results[20:])
    print("10k picks", search.reshape(10, -1, 8).mean(axis=1).argmax(axis=1))
    leader = search.mean(axis=0).argmax()
    print("100k pick", leader, "audit")
    report(audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    benchmark(args.data, args.root)
