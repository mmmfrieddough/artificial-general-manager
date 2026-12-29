"""Estimate the chance a player's role has ended from gaps in carries and targets."""

import sys
from pathlib import Path

import numpy as np
from fantasy_engine.play_by_play.parameters import expit
from fantasy_engine.play_by_play.roles import silence
from live_cases import RB, TE, WR, past_season


def examples(game, side):
    lines = game.sides[side]
    rush = sum(line[23] for pid, line in lines.items() if game.positions[pid] == RB)
    targets = sum(line[58] for line in lines.values())
    states = {i: state for i, _, state, *_ in game.states}
    plays = [(i, down) for i, club, down in game.downs if club == side]
    downs = tuple(down for _, down in plays)
    for j, (i, down) in enumerate(plays):
        if not j or down.drive == downs[j - 1].drive or i not in states:
            continue
        # Late substitutions for a lopsided score have a separate fit.
        if abs(states[i].margin) > 16:
            continue
        future = downs[j:]
        runs = sum(game.positions.get(d.runner) == RB for d in future)
        passes = sum(bool(d.target) for d in future)
        for pid, line in lines.items():
            if game.positions[pid] not in (RB, WR, TE):
                continue
            seen = silence(
                downs[:j],
                game.positions,
                pid,
                line[23],
                line[58],
                rush,
                targets,
                states[i].seconds,
            )
            if seen is None:
                continue
            x, carry, look = seen
            quiet = (1 - min(carry, 0.95)) ** runs * (1 - min(look, 0.95)) ** passes
            unused = all(pid not in (d.runner, d.target) for d in future)
            yield [*x, quiet, unused]


def fit(rows):
    data = np.array(rows)
    x, quiet, unused = data[:, :-2], data[:, -2], data[:, -1]
    stopped = np.full(len(x), 0.05)
    for _ in range(35):
        # A player getting no more work can also be active on every snap.
        label = unused * stopped / (stopped + (1 - stopped) * quiet)
        beta = np.zeros(x.shape[1])
        for _ in range(15):
            chance = expit(x @ beta)
            hessian = (x.T * (chance * (1 - chance))) @ x + 3 * np.eye(len(beta))
            step = np.linalg.solve(hessian, x.T @ (label - chance) - 3 * beta)
            beta += step
            if max(abs(step)) < 1e-8:
                break
        stopped = expit(x @ beta)
    return beta


def main(directory):
    rows = []
    for year in range(2018, 2026):
        past, _, _ = past_season(directory, year)
        for games in past.values():
            for game in games:
                for side in (0, 1):
                    rows.extend(examples(game, side))
        if year in (2021, 2025):
            print("Through", year, len(rows), fit(rows).round(4))
        past_season.cache_clear()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
