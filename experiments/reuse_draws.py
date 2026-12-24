"""Save player scores from independent NFL game draws for the sampling study."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np
from season_games import RULES, Model, ScoredBatch, draw_nfl, fit, league, player_ids

SEED = 905
SHARD = 4096


def prepare(data, players):
    global forecasts
    _, _, forecasts = league(data, Model(fit(data, player_ids(players))))


def generate(path):
    start = int(path.stem) * SHARD
    before = perf_counter()
    nfl = draw_nfl(forecasts, runs=SHARD, start=start, seed=SEED)
    scored = ScoredBatch(nfl, RULES)
    columns = []
    index = []
    for week, games in nfl.weeks.items():
        for key, game in games.items():
            for player, values in scored.points[game].items():
                index.append((week, key, player))
                # Partial PPR scores fall on multiples of 0.02 points.
                ticks = np.rint(values * 50).astype(np.int16)
                np.testing.assert_allclose(ticks / 50, values, atol=1e-10)
                columns.append(ticks)
    np.savez(path, scores=np.array(columns), index=index)
    return path.stem, perf_counter() - before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--shards", type=int, default=32)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True)
    start = perf_counter()
    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=prepare,
        initargs=(args.data, args.players),
    ) as pool:
        for shard, seconds in pool.map(
            generate, [args.output / f"{i}.npz" for i in range(args.shards)]
        ):
            print(
                shard, round(seconds, 2), round(perf_counter() - start, 2), flush=True
            )
