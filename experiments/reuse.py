"""Recombine NFL games in the four-week season experiment."""

import argparse
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np
from reuse_draws import SEED, SHARD
from season_games import DST, RB, RULES, SEATS, TE, WR, Archive, K, prepared, score

BLOCK = 256


def choices(data):
    """The same weekly snake as season_games, plus mutually exclusive changes."""
    archive = Archive(data / "2025.json.gz")
    projections = prepared(archive)
    rosters = []
    prices = {}
    spares = {}
    for week in range(14, 18):
        teams = [[] for _ in range(12)]
        pool = {pos: [] for pos in SEATS}
        for (_, w), players in projections.items():
            if week != w:
                continue
            for pid, line in players.items():
                pos = archive.pos(pid)
                if pos in pool:
                    prices[w, pid] = score(line, RULES, position_ids=(pos,))
                    pool[pos].append(pid)
        for pos, count in SEATS.items():
            ranked = sorted(pool[pos], key=lambda p: (-prices[week, p], p))
            for i in range(count):
                for t in range(12):
                    teams[t].append(ranked[i * 12 + (t if i % 2 == 0 else 11 - t)])
            if week == 14:
                spares[pos] = ranked[count * 12 :]
        rosters.append(teams)
    menus = []
    for t, team in enumerate(rosters[0]):
        receivers = [p for p in team if archive.pos(p) == WR]
        menus.append(
            (t, [[(receivers[-1], p)] for p in [receivers[-1], *spares[WR][:7]]])
        )
    swaps = [
        (
            next(p for p in reversed(rosters[0][-1]) if archive.pos(p) == pos),
            spares[pos][0],
        )
        for pos in (WR, RB, TE, K, DST)
    ]
    menus.append(
        (
            11,
            [
                [pair for i, pair in enumerate(swaps) if mask & (1 << i)]
                for mask in range(32)
            ],
        )
    )
    return rosters, menus


def design(rosters, menus, index):
    location = {(int(w), int(p)): i for i, (w, _, p) in enumerate(index)}
    starters = np.array(
        [
            [[location[w, p] for p in team] for team in teams]
            for w, teams in enumerate(rosters, 14)
        ]
    )
    teams = []
    changes = []
    for t, menu in menus:
        for plan in menu:
            teams.append(t)
            changes.append([(location[14, a], location[14, b]) for a, b in plan])
    return starters, np.array(teams), changes


def evaluate(scores, design):
    starters, teams, changes = design
    totals = scores[starters].sum(axis=2, dtype=np.int32)
    options = totals[0, teams]
    for i, moves in enumerate(changes):
        for a, b in moves:
            options[i] += scores[b].astype(np.int32) - scores[a]
    return totals, teams, options


def seed(regular, teams, options, coins):
    """One regular game, one division, points for as the first tiebreaker."""
    opponents = np.arange(12) ^ 1
    n = len(coins)
    points = np.broadcast_to(regular.T, (len(teams), n, 12)).copy()
    points[np.arange(len(teams)), :, teams] = options
    against = points[:, :, opponents]
    # After points for, head-to-head and division record cannot separate
    # this fixture's tied teams. Points against precedes the coin.
    result = np.sign(against - points)
    return np.lexsort(
        (np.broadcast_to(coins, points.shape), -against, -points, result), axis=-1
    )[:, :, :6]


def champions(playoffs, field):
    """Non-reseeding six-team bracket. Indices in the field break playoff ties."""
    row = np.arange(field.shape[1])

    def team(rank):
        return field[np.arange(len(field))[:, None], row, rank]

    def advance(week, a, b):
        av = playoffs[week, team(a), row]
        bv = playoffs[week, team(b), row]
        return np.where((av > bv) | ((av == bv) & (a < b)), a, b)

    left = advance(1, 0, advance(0, 3, 4))
    right = advance(1, 1, advance(0, 2, 5))
    return team(advance(2, left, right))


def joint_wins(points):
    """P(i beats j and k beats l in the same week), with i and k winning ties."""
    n = points.shape[1]
    win = (points[:, None] >= points[None, :]).reshape(144, n).astype(float)
    return (win @ win.T / n).reshape(12, 12, 12, 12)


def outcomes(joint, a, b, c, d):
    both = joint[a, b, c, d]
    first = joint[a, b, a, b]
    second = joint[c, d, c, d]
    return (
        (a, c, both),
        (a, d, first - both),
        (b, c, second - both),
        (b, d, 1 - first - second + both),
    )


def integrated(playoffs, field, teams):
    """Average over the full empirical product of three independent weeks."""
    q, s = map(joint_wins, playoffs[:2])
    final = (playoffs[2, :, None] >= playoffs[2, None, :]).mean(axis=2)
    prob = np.zeros(field.shape[:2])
    rows, cols = np.where((field == teams[:, None, None]).any(axis=2))
    target = teams[rows]
    a, b, c, d, e, f = field[rows, cols].T
    answer = np.zeros(len(target))
    for x, y, p in outcomes(q, d, e, c, f):
        for u, v, r in outcomes(s, a, x, b, y):
            # Seed 1 wins ties. A 4 or 5 beats only seed 6 on a tie.
            left = np.where((u == a) | (v == f), final[u, v], 1 - final[v, u])
            answer += (
                p * r * np.where(target == u, left, np.where(target == v, 1 - left, 0))
            )
    prob[rows, cols] = answer
    return prob


def permute(scores, groups, rng):
    """Keep game correlations intact and blocks independent for error estimates."""
    n = scores.shape[1]
    mixed = np.empty_like(scores)
    for group in groups:
        order = rng.permuted(np.arange(n).reshape(-1, BLOCK), axis=1).ravel()
        mixed[group] = scores[group][:, order]
    return mixed


def run(args):
    root, number, rosters, menus = args
    with np.load(root / f"{number}.npz") as data:
        scores, index = data["scores"], data["index"]
    layout = design(rosters, menus, index)
    games = [np.flatnonzero(index[:, 1] == key) for key in np.unique(index[:, 1])]
    weeks = [np.flatnonzero(index[:, 0] == w) for w in np.unique(index[:, 0])]
    rng = np.random.default_rng([SEED, number])

    def coin_row(run):
        coin = random.Random(f"{SEED}/{run}")
        return [coin.random() for _ in range(12)]

    coins = np.array([coin_row(number * SHARD + i) for i in range(SHARD)])
    results = {}

    def average(x):
        return x.reshape(len(x), -1, BLOCK).mean(axis=2).T

    def play(values, exact=False):
        chunks = []
        for start in range(0, SHARD, 1024):
            sl = slice(start, start + 1024)
            totals, teams, options = evaluate(values[:, sl], layout)
            field = seed(totals[0], teams, options, coins[sl])
            title = champions(totals[1:], field) == teams[:, None]
            margin = np.sign(options - totals[0, teams ^ 1])
            metrics = [title, 0.5 + 0.5 * margin]
            if exact:
                metrics.append(
                    np.hstack(
                        [
                            integrated(
                                totals[1:, :, i : i + BLOCK],
                                field[:, i : i + BLOCK],
                                teams,
                            )
                            for i in range(0, 1024, BLOCK)
                        ]
                    )
                )
            chunks.append(np.stack(metrics))
        return np.concatenate(chunks, axis=-1)

    start = perf_counter()
    base = play(scores)
    results["plain"] = average(base[0])
    results["weekly"] = average(base[1])
    # Each menu starts with the unchanged lineup, including the 32-way menu.
    baseline = np.repeat([*range(0, 96, 8), 96], [8] * 12 + [32])
    results["changes"] = average(base[0] != base[0, baseline])
    direct = perf_counter()
    results["integrated"] = average(play(scores, True)[2])
    costs = {"direct": direct - start, "integrated": perf_counter() - direct}
    switches = results["changes"].copy()
    integrated_sum = results["integrated"].copy()
    for name, groups, count in [("weeks", weeks, 4), ("games", games, 16)]:
        acc = base.copy()
        for k in range(2, count + 1):
            cross = name == "games" and k <= 4
            before = perf_counter()
            draw = play(permute(scores, groups, rng), cross)
            label = "crossed" if cross else name
            costs[label] = costs.get(label, 0) + perf_counter() - before
            acc += draw[:2]
            if name == "games":
                switches += average(draw[0] != draw[0, baseline])
            if cross:
                integrated_sum += average(draw[2])
            if k in (4, 16):
                results[name + str(k)] = average(acc[0] / k)
                if name == "games":
                    results["weekly" + str(k)] = average(acc[1] / k)
                    results["changes" + str(k)] = switches / k
                    if cross:
                        results["integrated4"] = integrated_sum / k
    np.savez(root / f"result-{number}.npz", **results)
    return number, {key: round(value, 3) for key, value in costs.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("draws", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stop", type=int, default=32)
    args = parser.parse_args()
    rosters, menus = choices(args.data)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for report in pool.map(
            run, [(args.draws, i, rosters, menus) for i in range(args.start, args.stop)]
        ):
            print(*report, flush=True)
