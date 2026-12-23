"""Simple distribution benchmarks fitted on seasons before the test panel."""

from bisect import bisect_left
from collections import Counter, defaultdict
from random import Random
from statistics import fmean

from game_cases import ROLES, archive, cases, leaders
from replay import TRAIN
from scorecard import measures, win


def scale(mu):
    return max(5, mu) ** 0.5


class Reference:
    def __init__(self, directory, ids, counts):
        self.stats = defaultdict(list)
        self.errors = []
        for game in archive(directory, TRAIN, ids, counts):
            _, _, snap, truth = next(cases(*game))
            players = list(leaders(snap))
            projected = measures(snap.sides, players)
            actual = measures(truth.lines, players, truth.drives)
            for (side, name), value in actual.items():
                self.stats[name].append((projected.get((side, name), 0), value))
            if len(players) == 2 * len(ROLES):
                self.errors.append(
                    {
                        (side, role): (actual[side, role + ".ppr"] - mu) / scale(mu)
                        for side, role, _ in players
                        for mu in [projected[side, role + ".ppr"]]
                    }
                )
        rng = Random(3242)
        for rows in self.stats.values():
            # Break ties at the 64-neighbor cutoff without favoring low outcomes.
            rng.shuffle(rows)
            rows.sort(key=lambda pair: pair[0])
        self.center = {
            role: fmean(row[side, role] for row in self.errors for side in (0, 1))
            for role in ROLES
        }

    def marginal(self, name, projection, fraction):
        rows = self.stats[name]
        if name == "team.drives":
            return [v * fraction for _, v in rows]
        left = bisect_left(rows, (projection,)) - 1
        right = left + 1
        values = []
        for _ in range(min(len(rows), 64)):
            if left >= 0 and (
                right == len(rows)
                or projection - rows[left][0] < rows[right][0] - projection
            ):
                values.append(rows[left][1] * fraction)
                left -= 1
            else:
                values.append(rows[right][1] * fraction)
                right += 1
        return values

    def scores(self, key, projected, runs, seed):
        # Sharing a residual row preserves same-game dependence. Independent
        # permutations give the control exactly the same player marginals.
        rng = Random(f"{seed}/reference/{key}")
        samples = [(rng.choice(self.errors), rng.randrange(2)) for _ in range(runs)]
        for (side, name), mu in projected.items():
            if name.endswith(".ppr"):
                role = name.split(".")[0]
                linked = [
                    mu + scale(mu) * (row[side ^ swap, role] - self.center[role])
                    for row, swap in samples
                ]
                independent = linked.copy()
                Random(f"{seed}/{key}/{side}/{role}").shuffle(independent)
                yield (side, role), (linked, independent)


def lineups(week, pool, seed):
    # Disjoint starter lineups. Half favor a QB and his own WR to exercise
    # the covariance that a uniform league-wide sample rarely encounters.
    rng = Random(f"{seed}/lineups/{week}")
    for i in range(100):
        used = set()
        matchup = []
        for _ in range(2):
            team = []
            for slot in ("QB", "RB", "RB", "WR", "WR", "TE", "flex", "K", "DST"):
                roles = {"WR": ("WR1", "WR2"), "flex": ("WR1", "WR2", "RB", "TE")}.get(
                    slot, (slot,)
                )
                choices = [k for k in pool if k[2] in roles and k[3] not in used]
                if slot == "flex" and not matchup:
                    # Leave enough players at each position for the second lineup.
                    available = Counter(k[2].rstrip("12") for k in choices)
                    required = {"RB": 2, "TE": 1, "WR": 2}
                    choices = [
                        k
                        for k in choices
                        if available[k[2].rstrip("12")] > required[k[2].rstrip("12")]
                    ]
                if i % 2 and len(team) == 3:
                    choices = [k for k in choices if k[:2] == team[0][:2]] or choices
                if not choices:
                    return
                choice = rng.choice(choices)
                used.add(choice[3])
                team.append(choice)
            matchup.append(team)
        yield matchup


def matchups(week, pool, seed, stats, odds):
    for matchup in lineups(week, pool, seed):
        totals = []
        for team in matchup:
            columns = zip(*(pool[k] for k in team))
            totals.append([[sum(xs) for xs in zip(*group)] for group in columns])
        # Floating-point residue from summing scores can turn ties into wins.
        margins = [[round(x - y, 10) for x, y in zip(a, b)] for a, b in zip(*totals)]
        actual, _, linked, _ = margins
        for model, idx in (("candidate", 1), ("correlated", 2), ("independent", 3)):
            for side in totals:
                stats["lineup." + model].add(
                    week, side[0][0], side[idx], reference=side[2]
                )
            stats["margin." + model].add(
                week, actual[0], margins[idx], reference=linked
            )
            odds[model].add(week, win(margins[idx]), win(actual), win(linked))
