"""Forecast one shared remaining regulation box score from a pre-snap snapshot."""

import math
from bisect import bisect_right
from collections import Counter, defaultdict
from copy import copy
from dataclasses import dataclass
from itertools import accumulate
from random import Random
from statistics import fmean, linear_regression, stdev

from game_cases import archive
from game_draw import (
    DEFENSE,
    KICKER,
    PASSER,
    RECEIVER,
    RUNNER,
    Library,
    Outcome,
    Sample,
    State,
    defense,
    reconcile,
    weight,
)
from games import totals
from model import QB, RB, TE, WR, _solve_square
from replay import TRAIN, field_goal

# One side of each accounting identity. Include the other team's columns
# in the same covariance matrix, e.g. a lead trades carries for opposing passes.
STATS = (0, 1, 3, 4, 20, 23, 24, 25, 64, 72, 84, 75)


def box(lines):
    return tuple(t[k] for t in lines for k in STATS)


def swap_sides(values):
    return values[len(STATS) :] + values[: len(STATS)]


class Balance:
    """Weight paired boxes by a Gaussian density ratio conditioned on projections."""

    def __init__(self, projected, actual):
        # Pool both orientations so the same calibration applies to either side.
        def pool(matrix):
            return [row[i : i + len(STATS)] for row in matrix for i in (0, len(STATS))]

        inputs = pool(projected)
        observed = pool(actual)
        self.fit = []
        for x, y in zip(zip(*inputs), zip(*observed)):
            slope = linear_regression(x, y).slope if min(x) != max(x) else 0.0
            self.fit.append(
                (fmean(x), fmean(y), max(stdev(y), 0.01), max(0, min(1, slope)))
            )
        self.fit *= 2
        residuals = []
        outcomes = []
        for projection, row in zip(projected, actual):
            z = [(v - m) / sd for v, (_, m, sd, _) in zip(row, self.fit)]
            outcomes.extend((z, swap_sides(z)))
            error = [a - b for a, b in zip(z, self.shift(projection))]
            residuals.extend((error, swap_sides(error)))
        self.cov = self.covariance(residuals)
        unconditional = self.covariance(outcomes)
        # The log density ratio has a quadratic penalty we can precompute
        # per path and a linear term that depends on the requested matchup.
        self.penalty = []
        for i in range(len(self.fit)):
            unit = [float(i == j) for j in range(len(self.fit))]
            self.penalty.append(
                [
                    a - b
                    for a, b in zip(
                        _solve_square(self.cov, unit),
                        _solve_square(unconditional, unit),
                    )
                ]
            )

    def covariance(self, residuals):
        # The diagonal ridge stabilizes the inverse for correlated stats.
        cols = list(zip(*residuals))
        return [
            [
                sum(a * b for a, b in zip(x, y)) / len(x) + 0.12 * (i == j)
                for i, x in enumerate(cols)
            ]
            for j, y in enumerate(cols)
        ]

    def shift(self, projected):
        return [
            slope * (p - mean) / sd
            for p, (mean, _, sd, slope) in zip(projected, self.fit)
        ]

    def adjust(self, path):
        fraction = path.state.seconds / 3600 if path.state else 1
        z = [
            (value - fraction * mean) / sd
            for value, (_, mean, sd, _) in zip(path.box, self.fit)
        ]
        path.penalty = -0.5 * sum(
            x * math.sumprod(row, z) for x, row in zip(z, self.penalty)
        )

    def coefficients(self, projected):
        shift = self.shift(projected)
        z = _solve_square(self.cov, shift)
        return tuple(x / sd for x, (_, _, sd, _) in zip(z, self.fit))


def group(pos, line, role):
    if role == RUNNER:
        return "mobile" if pos == QB and line[24] > 4 * line[23] else pos == QB
    if pos == WR:
        return "deep" if line[42] > 13 * line[53] else "short"
    return pos


def band(role, yards):
    return bisect_right((0, 4, 7, 12) if role == RUNNER else (1, 5, 10, 15, 25), yards)


class Gains:
    """Learn which projected roles account for short and long gains."""

    def __init__(self):
        self.counts = defaultdict(Counter)
        self.unlisted = Counter()
        self.total = Counter()
        self.kneels = 0

    def observe(self, role, yards, pos, line):
        bucket = band(role, yards)
        self.counts[role, None][bucket] += 1
        self.counts[role, group(pos, line, role)][bucket] += 1

    def ratio(self, role, bucket, kind):
        counts = self.counts[role, kind]
        all_gains = self.counts[role, None]
        if not all_gains[bucket]:
            return 1.0
        expected = all_gains[bucket] / all_gains.total()
        # Shrink sparse groups toward the overall mix with 100 extra plays.
        return (counts[bucket] / expected + 100) / (counts.total() + 100)


@dataclass(slots=True)
class History:
    key: str
    spots: list
    clock: list
    kneels: set
    blowout: set
    changes: list


@dataclass(slots=True)
class Continuation:
    sample: Sample
    box: tuple
    history: History
    state: State | None
    kick: int | None = None
    elapsed: int = 0  # seconds to the last eligible snap of this half
    penalty: float = 0


def distance(query, source):
    # Use a narrower clock window and distinguish a tying FG from a
    # required touchdown as the end of regulation approaches.
    seconds = query.seconds
    clock = min(40.0, max(2.0, min(seconds, abs(seconds - 1800)) / 5))
    if query.margin < -3 and seconds <= 60:
        clock = max(clock, 8)
    late = max(0, 1 - seconds / 180)
    return (
        ((query.seconds - source.seconds) / clock) ** 2
        + ((min(21, max(-21, query.margin)) - min(21, max(-21, source.margin))) / 7)
        ** 2
        + late * 8 * ((query.margin < -8) != (source.margin < -8))
        + late * 9 * ((query.margin < -3) != (source.margin < -3))
        + late * 6 * ((query.margin > 0) != (source.margin > 0))
        + ((query.yardline - source.yardline) / (14 - 6 * late)) ** 2
        + (math.log((query.yardline + 1) / (source.yardline + 1))) ** 2
        + ((query.down - source.down) / 1.5) ** 2
        + 3 * ((query.down == 4) != (source.down == 4))
        + (math.log((query.distance + 1) / (source.distance + 1))) ** 2
        + (
            (query.own_timeouts - source.own_timeouts) ** 2
            + (query.other_timeouts - source.other_timeouts) ** 2
        )
        * (0.1 + late * 0.4)
    )


class Kicks:
    def __init__(self, results):
        # Fit across all kicks since nearby game states may contain only makes.
        self.intercept = self.slope = 0.0
        for _ in range(10):
            aa, ab, bb, ga, gb = 1e-5, 0.0, 1e-5, 0.0, 0.0
            for yards, made in results:
                x = yards - 40
                p = self.chance(yards)
                v = p * (1 - p)
                aa += v
                ab += x * v
                bb += x * x * v
                ga += made - p
                gb += x * (made - p)
            da, db = _solve_square([[aa, ab], [ab, bb]], [ga, gb])
            self.intercept += da
            self.slope += db

    def chance(self, yards):
        return 1 / (1 + math.exp(-self.intercept - self.slope * (yards - 40)))


def extra_point(play):
    return any(k == 87 for _, _, stats in play.credits for k, _ in stats)


def compatible_drive(path, state):
    sample = path.sample
    # A trailing team may kneel to set up a field goal.
    check_kneels = state.margin < 0 and state.seconds <= 120 and path.kick is None
    if not check_kneels and state.down != 4:
        return True
    fourth = state.down == 4
    failed = False
    for i in range(sample.start, len(sample.plays)):
        play = sample.plays[i]
        if i > sample.start and play.starts_drive:
            break
        if check_kneels and i in path.history.kneels:
            return False
        if not play.credits or extra_point(play):
            continue
        if failed:
            return False
        if fourth:
            # The opening snap must earn a new series before any further
            # scrimmage play or field goal on this drive.
            values = {k: v for _, _, stats in play.credits for k, v in stats}
            gain = values.get(3, values.get(24, 0))
            fourth = False
            failed = bool(
                state.distance >= state.yardline
                or gain < state.distance
                or values.get(4)
                or values.get(25)
                or values.get(72)
            )
    return True


def live_paths(bins, state):
    best = {}
    bucket = Library.bucket(state)
    for minute in range(bucket - 1, bucket + 2):
        for path in bins.get(minute, ()):
            source = path.state
            if (source.seconds > 1800) != (state.seconds > 1800):
                continue
            if abs(source.seconds - state.seconds) > min(
                60, max(15, state.seconds * 0.5)
            ):
                continue
            if path.kick is not None:
                yards = path.kick + state.yardline - source.yardline
                if not 18 <= yards <= 69 or (state.seconds <= 30 and state.margin < -3):
                    continue
            left = state.seconds - 1800 if state.seconds > 1800 else state.seconds
            if left <= 8 and path.elapsed and (left <= 4 or path.elapsed >= left):
                continue
            if not compatible_drive(path, state):
                continue
            cost = distance(state, source)
            key = path.history.key
            if key not in best or best[key][0] > cost:
                best[key] = (cost, path)
    if not best:
        raise ValueError("No historical support for this game state")
    return best.values()


def relocate(credits, spot):
    # Both credits for a completed pass must move together.
    td = any(v for _, _, stats in credits for k, v in stats if k in (4, 25))
    for role, event, stats in credits:
        values = tuple(
            (
                k,
                (spot if td else max(spot - 100, min(v, spot - 1)))
                if k in (3, 24, 42)
                else v,
            )
            for k, v in stats
        )
        yield role, event, values


class Model:
    def __init__(self, directory, ids):
        kicks = []
        self.gains = Gains()
        self.bins = defaultdict(list)
        projected = []
        actual = []
        kneels = 0
        for key, sides, positions, rows, (entries, states) in archive(
            directory, TRAIN, ids, Counter()
        ):
            history = History(
                key,
                [int(row["yardline_100"] or 0) for row in rows],
                [int(row["game_seconds_remaining"] or 0) for row in rows],
                {i for i, row in enumerate(rows) if row["qb_kneel"] == "1"},
                {
                    i
                    for i, row in enumerate(rows)
                    if row["qtr"] == "4"
                    and abs(int(row["score_differential"] or 0)) >= 17
                },
                [None, None],
            )
            kneels += len(history.kneels)
            attempts = self._observe(entries, sides, positions, history)
            projected.append(box(map(totals, sides)))
            actual.append(self._index(history, entries, states, rows, attempts, kicks))
        if not actual:
            raise ValueError("No eligible training games")
        self.gains.kneels = kneels / (2 * len(actual))
        self.kicks = Kicks(kicks)
        self.balance = Balance(projected, actual)
        for paths in self.bins.values():
            for path in paths:
                self.balance.adjust(path)

    def _observe(self, entries, sides, positions, history):
        attempts = [Counter(), Counter()]
        for i, (_, credits) in enumerate(entries):
            if i in history.kneels:
                continue
            for side, pid, stats in credits:
                line = sides[side].get(pid)
                values = dict(stats)
                for stat in (23, 58):
                    if stat in values:
                        self.gains.total[stat] += 1
                        if not line or line[stat] <= 0:
                            self.gains.unlisted[stat] += 1
                if line and (53 in values or 23 in values):
                    role = RECEIVER if 53 in values else RUNNER
                    self.gains.observe(
                        role,
                        values[42 if role == RECEIVER else 24],
                        positions[pid],
                        line,
                    )
                if 0 in values:
                    attempts[side][pid] += 1
        return attempts

    def _index(self, history, entries, states, rows, attempts, kicks):
        last = [None, None]
        change_at = [None, None]
        lookup = {sample.start: (game.state, sample) for game, sample in states}
        remaining = Counter(), Counter()
        kick = None
        latest = {}
        for i in reversed(range(len(entries))):
            play, credits = entries[i]
            for side, pid, stats in credits:
                for k, v in stats:
                    remaining[side][k] += v
                    if k == 0 and attempts[side][pid] >= 3:
                        if last[side] is not None and last[side] != pid:
                            history.changes[side] = change_at[side]
                        last[side] = pid
                        change_at[side] = i
            if rows[i]["field_goal_result"]:
                kick = int(rows[i]["kick_distance"])
                kicks.append((kick, int(rows[i]["field_goal_result"] == "made")))
            if i in lookup:
                state, sample = lookup[i]
                latest.setdefault(state.seconds > 1800, state.seconds)
                self.bins[Library.bucket(state)].append(
                    Continuation(
                        sample,
                        box(remaining),
                        history,
                        state,
                        kick,
                        state.seconds - latest[state.seconds > 1800],
                    )
                )
            if play.starts_drive:
                kick = None
        whole = box(remaining)
        self.bins[None].append(
            Continuation(Sample([play for play, _ in entries]), whole, history, None)
        )
        return whole

    def prepare(self, snapshot, unavailable=()):
        return Forecast(self, snapshot, set(unavailable))

    def predict(self, snapshot, runs, seed):
        forecast = self.prepare(snapshot)
        for run in range(runs):
            yield forecast.draw(run, seed)


class Roster:
    def __init__(self, lines, positions, recorded, inactive, gains, recent):
        self.lines = {
            p: line for p, line in reconcile(lines).items() if p not in inactive
        }
        self.dst = defense(self.lines)
        if self.dst is None:
            raise ValueError("A team defense is required")
        self.positions = positions
        candidates = [
            p for p in self.lines if positions[p] == QB or self.lines[p][0] > 0
        ]
        self.passer = max(candidates, key=lambda p: self.lines[p][0], default=0)
        backups = [p for p in self.lines if p != self.passer and positions[p] == QB]
        self.backup = max(backups, key=lambda p: self.lines[p][0], default=0)
        self.switched = bool(
            len(recent) == 3
            and recent[0]
            and len(set(recent)) == 1
            and recent[0] != self.passer
            and recent[0] not in inactive
        )
        if self.switched:
            self.backup = recent[0] if recent[0] in self.lines else 0
        self.lead = max(
            (p for p in self.lines if positions[p] == RB and self.lines[p][23] > 0),
            key=lambda p: self.lines[p][23],
            default=None,
        )
        self.receivers = set(
            sorted(
                (
                    p
                    for p in self.lines
                    if positions[p] in (WR, TE) and self.lines[p][58] > 0
                ),
                key=lambda p: (-self.lines[p][58], p),
            )[:3]
        )
        if self.passer:
            # Kneels go directly to the QB, so count them only once.
            qb = self.lines[self.passer].copy()
            qb[23] = max(qb[25], qb[23] - gains.kneels)
            self.lines[self.passer] = qb
        self.kicker = max(self.lines, key=lambda p: self.lines[p][84])
        if self.lines[self.kicker][84] <= 0:
            self.kicker = 0
        self.gains = gains
        self.remainder = {}
        self.roles = {}
        self.rates = {}
        for role, stat in ((RECEIVER, 58), (RUNNER, 23)):
            players = sorted(p for p, v in self.lines.items() if v[stat] > 0)
            total = sum(self.lines[p][stat] for p in players)
            seen = sum(v[stat] for v in recorded.values())
            self.roles[role] = players
            self.remainder[role] = gains.unlisted[stat] / max(1, gains.total[stat])
            # Each gamma multiplier starts with mean one. Observed touches
            # add to its shape and expected touches so far add to its rate.
            for p in players:
                pos = positions[p]
                strength = 90 if role == RECEIVER else 55 if pos == QB else 17
                shape = strength * self.lines[p][stat] / total
                got = recorded[p][stat] if p in recorded else 0
                self.rates[role, p] = (shape + got, shape * (1 + seen / strength))
        self.weights = {}

    def resting(self, u):
        if u < 0.15:
            return self.receivers | {self.lead}
        return {self.lead} if u < 0.45 else set()

    def touches(self, rng):
        return {
            key: rng.gammavariate(shape, 1 / scale)
            for key, (shape, scale) in self.rates.items()
        }

    def choose(self, rng, role, event, stats, factors, sub, rest, cumulative):
        players = self.roles[role]
        u = rng.random()
        missing = self.remainder[role]
        if not players or u < missing:
            return 0
        bucket = None
        if event in (23, 53):
            bucket = band(role, dict(stats)[24 if role == RUNNER else 42])
        key = role, event, bucket
        if key not in self.weights:
            weights = [max(0, weight(self.lines[p], role, event)) for p in players]
            if not sum(weights):
                weights = [
                    self.lines[p][58 if role == RECEIVER else 23] for p in players
                ]
            if bucket is not None:
                for i, p in enumerate(players):
                    kind = group(self.positions[p], self.lines[p], role)
                    weights[i] *= self.gains.ratio(role, bucket, kind)
            self.weights[key] = weights
        # One draw fixes the workload factors and has at most two sets
        # of active players per side, before and during a blowout.
        lookup = key, bool(rest)
        if lookup not in cumulative:
            cumulative[lookup] = list(
                accumulate(
                    0 if p in rest else w * factors[role, p]
                    for p, w in zip(players, self.weights[key])
                )
            )
        values = cumulative[lookup]
        if not values[-1]:
            return 0
        index = bisect_right(
            values, (u - missing) / (1 - missing) * values[-1], hi=len(players) - 1
        )
        pid = players[index]
        return self.backup if sub and pid == self.passer else pid


def sample_weights(scores):
    # Keep the sharpest weights that meet the effective sample size target.
    high = max(scores)
    if not all(map(math.isfinite, scores)):
        raise ValueError("Non-finite game weights")
    target = min(24, len(scores) * 0.5)
    lo, hi = 0.0, 1.0
    factor = 1.0
    for _ in range(13):
        weights = [math.exp((score - high) * factor) for score in scores]
        if sum(weights) ** 2 >= target * math.sumprod(weights, weights):
            if factor == 1.0:
                return list(accumulate(weights))
            lo = factor
        else:
            hi = factor
        factor = (lo + hi) / 2
    return list(accumulate(math.exp((score - high) * lo) for score in scores))


class Forecast:
    def __init__(self, model, snapshot, inactive):
        if snapshot.state is not None and snapshot.offense not in (0, 1):
            raise ValueError("Live state needs a possession side")
        self.key = snapshot.key
        self.state = snapshot.state
        self.offense = snapshot.offense or 0
        self.recorded = snapshot.recorded
        self.positions = {
            p: snapshot.positions[p] for side in snapshot.sides for p in side
        }
        self._snapshot = snapshot
        self._gains = model.gains
        self._inactive = inactive
        self.rosters = [self._roster(i) for i in range(2)]
        self.kicks = model.kicks
        if self.state and self.state.seconds == 0:
            return
        beta = model.balance.coefficients(box(map(totals, snapshot.sides)))
        swapped = swap_sides(beta)
        if self.state:
            pool = live_paths(model.bins, self.state)
        else:
            pool = [(0.0, p) for p in model.bins[None]]
        self.paths = []
        scores = []
        for cost, path in pool:
            coefficients = swapped if path.sample.first != self.offense else beta
            self.paths.append(path)
            scores.append(
                math.sumprod(coefficients, path.box) + path.penalty - 0.5 * cost
            )
        self.weights = sample_weights(scores)

    def _roster(self, side):
        return Roster(
            self._snapshot.sides[side],
            self.positions,
            self.recorded[side],
            self._inactive,
            self._gains,
            self._snapshot.recent_passers[side],
        )

    def without(self, absent):
        """Redistribute player credits while keeping the sampled plays fixed."""
        other = copy(self)
        other._inactive = self._inactive.union(absent)
        other.rosters = [
            other._roster(i) if absent.intersection(lines) else self.rosters[i]
            for i, lines in enumerate(self._snapshot.sides)
        ]
        return other

    def draw(self, run, seed=0):
        if self.state and self.state.seconds == 0:
            return Outcome(tuple({r.dst: Counter()} for r in self.rosters), (0, 0))
        prefix = f"{seed}/{self.key}/{run}"
        path = Random(prefix + "/game").choices(self.paths, cum_weights=self.weights)[0]
        sample = path.sample
        flip = sample.first ^ self.offense
        lines = defaultdict(Counter), defaultdict(Counter)
        drives = [0, 0]
        cumulative = {}, {}
        streams = {}
        factors = []
        rest = []
        replaced = []
        for side, roster in enumerate(self.rosters):
            lines[side][roster.dst] = Counter()
            rest.append(roster.resting(Random(f"{prefix}/{side}/rest").random()))
            replaced.append(
                roster.switched and Random(f"{prefix}/{side}/passer").random() < 0.9
            )
            factors.append(roster.touches(Random(f"{prefix}/{side}/usage")))
            for role in (RECEIVER, RUNNER):
                streams[side, role] = Random(f"{prefix}/{side}/{role}")
        opening = self.state is not None
        offset = self.state.yardline - path.state.yardline if opening else 0
        for i in range(sample.start, len(sample.plays)):
            play = sample.plays[i]
            if self.state and self.state.seconds <= 60 and i > sample.start:
                elapsed = path.state.seconds - path.history.clock[i]
                if elapsed >= self.state.seconds and not extra_point(play):
                    break
            side = play.side ^ flip
            roster = self.rosters[side]
            if play.starts_drive and (not self.state or i > sample.start):
                drives[side] += 1
                opening = False
            change = path.history.changes[play.side]
            sub = replaced[side] or (change is not None and sample.start <= change <= i)
            blowout = (
                (self.state.seconds <= 900 and abs(self.state.margin) >= 17)
                if opening
                else i in path.history.blowout
            )
            credits = play.credits
            if opening and credits:
                if credits[0][0] == KICKER and path.kick is not None:
                    yards = path.kick + offset
                    made = Random(prefix + "/kick").random() < self.kicks.chance(yards)
                    credits = (field_goal(yards, int(made)),)
                elif path.history.spots[i]:
                    spot = max(1, min(99, path.history.spots[i] + offset))
                    credits = relocate(credits, spot)
            for role, event, stats in credits:
                if role == DEFENSE:
                    line = lines[1 - side][self.rosters[1 - side].dst]
                else:
                    if role == PASSER or (role == RUNNER and i in path.history.kneels):
                        pid = roster.backup if sub else roster.passer
                    elif role == KICKER:
                        pid = roster.kicker
                    else:
                        pid = roster.choose(
                            streams[side, role],
                            role,
                            event,
                            stats,
                            factors[side],
                            sub,
                            rest[side] if blowout else (),
                            cumulative[side],
                        )
                    line = lines[side][pid]
                for k, v in stats:
                    line[k] += v
        return Outcome(tuple(map(dict, lines)), tuple(drives))
