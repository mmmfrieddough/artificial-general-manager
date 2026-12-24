"""Research draw of remaining regulation stats. A sample is the rest of
one historical game, with the touches assigned to the requested rosters."""

from collections import Counter, defaultdict
from copy import copy
from dataclasses import dataclass
from heapq import nsmallest
from itertools import accumulate
from random import Random

from fantasy_engine.nfl_model import (
    DEFENSE,
    RECEIVER,
    RUNNER,
    Outcome,
    Sample,
    State,
    defense,
    minute,
    reconcile,
    totals,
    weight,
)


def state_features(state):
    # In the last two minutes a field goal can be the entire objective.
    must_score_td = state.seconds <= 120 and state.margin <= -4
    return (
        state.seconds / (10 if state.seconds <= 120 else 60),
        max(-16, min(state.margin, 16)) / 7,
        3 * must_score_td,
        state.yardline / 15,
        state.down / 2,
        state.distance / 10,
        state.own_timeouts / 3,
        state.other_timeouts / 3,
    )


def club_features(lines):
    t = totals(lines)
    return (t[0] / 5, t[23] / 5, t[3] / 50, t[24] / 30, t[4] + t[25])


@dataclass
class Game:
    key: str
    # Home first at kickoff, possession first for a live query.
    sides: tuple[dict, dict]
    state: State | None = None

    def features(self):
        pre = tuple(x for lines in self.sides for x in club_features(lines))
        if self.state is None:
            return pre
        weight = self.state.seconds / 3600
        return state_features(self.state) + tuple(weight * x for x in pre)


def recover(clubs, missing):
    """Restore a receiver only for a unique match in both directions."""
    gaps = {}
    for club, lines in clubs.items():
        t = totals(lines)
        gaps[club] = (t[1] - t[53], t[3] - t[42], t[4] - t[43])
    choices = defaultdict(list)
    for pid, line in missing.items():
        if line[58] <= 0 or line[53] <= 0:
            continue
        vector = (line[53], line[42], line[43])
        for club, gap in gaps.items():
            if all(abs(a - b) < 1e-4 for a, b in zip(vector, gap)):
                choices[pid].append(club)
    hits = Counter(c for cs in choices.values() for c in cs)
    return {
        pid: cs[0] for pid, cs in choices.items() if len(cs) == 1 and hits[cs[0]] == 1
    }


def remaining(sample):
    # Plays stay in home/away order. Map the sample's first team to side 0.
    for play in sample.plays[sample.start :]:
        yield play.side ^ sample.first, play


class Library:
    """Use one match per game so games with more snaps get no extra weight."""

    def __init__(self):
        self.bins = defaultdict(list)

    @staticmethod
    def bucket(state):
        return None if state is None else minute(state)

    def add(self, game, sample):
        seconds = game.state.seconds if game.state else None
        self.bins[self.bucket(game.state)].append(
            (game.key, seconds, game.features(), sample)
        )

    def neighbors(self, game, count=32):
        if game.state is not None and game.state.seconds == 0:
            return [Sample([])]
        query = game.features()
        best = {}
        for key, _, features, sample in self.bins[self.bucket(game.state)]:
            distance = sum((x - y) ** 2 for x, y in zip(query, features))
            if key not in best or best[key][0] > distance:
                best[key] = (distance, sample)
        if not best:
            raise ValueError("No historical games for this clock")
        return [s for _, s in nsmallest(count, best.values(), key=lambda pair: pair[0])]


class Allocation:
    def __init__(self, lines):
        self.lines = reconcile(lines)
        self.pids = sorted(self.lines)
        self.dst = defense(lines)
        self.weights = {}
        self.factors = {}

    def vary(self, prefix, concentration):
        # Share one workload multiplier across scoring and ordinary touches.
        # Each positive share gets a gamma multiplier with mean one.
        adjusted = copy(self)
        adjusted.weights = {}
        adjusted.factors = {}
        for role, stat in ((RECEIVER, 58), (RUNNER, 23)):
            total = sum(line[stat] for line in self.lines.values())
            if not total:
                continue
            factors = []
            for pid in self.pids:
                shape = concentration[stat] * self.lines[pid][stat] / total
                if shape > 0:
                    rng = Random(f"{prefix}/work/{role}/{pid}")
                    factors.append(rng.gammavariate(shape, 1 / shape))
                else:
                    factors.append(0)
            adjusted.factors[role] = factors
        return adjusted

    def assign(self, rng, role, event):
        key = role, event
        if key not in self.weights:
            weights = [max(0, weight(self.lines[p], role, event)) for p in self.pids]
            if role in self.factors:
                weights = [w * f for w, f in zip(weights, self.factors[role])]
            if not sum(weights):
                fallback = (0, 58, 23, 84)[role]
                weights = [self.lines[p][fallback] for p in self.pids]
                if not sum(weights):
                    raise ValueError(f"No player for role {role}")
            self.weights[key] = list(accumulate(weights))
        return rng.choices(self.pids, cum_weights=self.weights[key])[0]


class Forecast:
    """Prepare once for repeated requests at the same state."""

    def __init__(self, library, game):
        self.key = game.key
        self.live = game.state is not None
        self.samples = library.neighbors(game)
        self.sides = [Allocation(lines) for lines in game.sides]

    def draw(self, run, seed=0, *, concentration=None):
        prefix = f"{seed}/{self.key}/{run}"
        sample = Random(prefix + "/game").choice(self.samples)
        sides = self.sides
        if concentration:
            sides = [
                s.vary(f"{prefix}/{i}", concentration) for i, s in enumerate(self.sides)
            ]
        lines = tuple({p: Counter() for p in team.pids} for team in sides)
        drives = [0, 0]
        streams = {}
        for side, play in remaining(sample):
            # A live query already includes the drive in progress at the snap.
            if play.starts_drive and not (
                self.live and play is sample.plays[sample.start]
            ):
                drives[side] += 1
            for role, event, values in play.credits:
                if role == DEFENSE:
                    dst = sides[1 - side].dst
                    if dst is None:
                        raise ValueError("Missing team defense")
                    line = lines[1 - side][dst]
                else:
                    key = side, role
                    if key not in streams:
                        streams[key] = Random(f"{prefix}/{side}/{role}")
                    pid = sides[side].assign(streams[key], role, event)
                    line = lines[side][pid]
                for stat, amount in values:
                    line[stat] += amount
        return Outcome(lines, (drives[0], drives[1]))


def draw_batch(requests, seed=0, *, concentration=None):
    """One remaining box score per (run id, prepared forecast)."""
    for run, forecast in requests:
        if concentration is None:
            yield forecast.draw(run, seed)
        else:
            yield forecast.draw(run, seed, concentration=concentration)
