"""Generate independent slices of a four-week NFL sample with absences."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np
from fantasy_engine.nfl_draws import GameDraws, NFLBatch, draw_nfl
from fantasy_engine.playing_chance import Health, miss_chance
from season_games import POSITIONS, Model, fit, forecast, player_ids, slates

SEED = 1905
SIZE = 5000


def chances(games):
    """The first game is already locked. Count only future games for each club."""
    ahead = {}
    sits = {}
    for week, slate in games.items():
        sits[week] = {}
        for home, away, game in slate:
            if game is games[14][0][2]:
                continue
            for team, side in zip((home, away), game.sides, strict=True):
                for p in side:
                    health = Health(POSITIONS[game.positions[p]])
                    sits[week][p] = miss_chance(health, ahead.get(team, 0))
                ahead[team] = ahead.get(team, 0) + 1
    return sits


def save(path, game):
    # The probability and absence rows share one ID column. draw_nfl builds
    # both mappings in the same player order.
    credits = [(p, s) for p, line in game.stats.items() for s in line]
    np.savez_compressed(
        path,
        positions=list(game.positions.items()),
        ids=list(game.chances),
        chances=list(game.chances.values()),
        absent=list(game.absent.values()),
        credits=credits,
        stats=[game.stats[p][s] for p, s in credits],
        drives=game.drives,
    )
    return sum(a.nbytes for a in game.arrays())


def load(path):
    with np.load(path) as data:
        positions = dict(data["positions"].tolist())
        ids = data["ids"].tolist()
        chances = dict(zip(ids, data["chances"].tolist(), strict=True))
        absent = dict(zip(ids, data["absent"], strict=True))
        stats = {p: {} for p in positions}
        for (p, s), values in zip(data["credits"].tolist(), data["stats"], strict=True):
            stats[p][s] = values
        return GameDraws(positions, stats, chances, absent, data["drives"])


def filename(key):
    return key.replace("/", "-") + ".npz"


def read(root, start, keys):
    return NFLBatch(
        range(start, start + SIZE),
        SEED,
        {
            w: {key: load(root / str(start) / filename(key)) for key in slate}
            for w, slate in keys.items()
        },
    )


def prepare(data, players, engine="joint"):
    global games, sits
    model = Model(fit(data, player_ids(players))) if engine == "joint" else None
    _, schedule = slates(data)
    sits = chances(schedule)
    games = {
        week: [forecast(model, s, week) for _, _, s in slate]
        for week, slate in schedule.items()
    }
    return schedule


def generate(path):
    start = int(path.name)
    path.mkdir()
    before = perf_counter()
    batch = draw_nfl(games, runs=SIZE, seed=SEED, start=start, sits=sits)
    drawn = perf_counter()
    raw = sum(
        save(path / filename(key), game)
        for slate in batch.weeks.values()
        for key, game in slate.items()
    )
    stored = perf_counter()
    size = sum(f.stat().st_size for f in path.iterdir())
    return start, drawn - before, stored - drawn, raw, size


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    parser.add_argument("--model", choices=("joint", "snaps"), default="joint")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    args.output.mkdir()
    start = perf_counter()
    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=prepare,
        initargs=(args.data, args.players, args.model),
    ) as pool:
        for report in pool.map(
            generate, [args.output / str(i * SIZE) for i in range(24)]
        ):
            print(*report, perf_counter() - start, flush=True)
