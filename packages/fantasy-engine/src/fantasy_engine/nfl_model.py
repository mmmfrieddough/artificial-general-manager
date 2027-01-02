"""Draw the rest of one NFL game's box score, from kickoff or a live down.

A draw replays the rest of one historical game and shares its plays out among
the requested players. Stats, positions, and players go by ESPN's ids.
"""

import json
import lzma
import math
from array import array
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from copy import copy
from dataclasses import dataclass, field
from enum import IntEnum
from importlib.resources import files
from itertools import accumulate
from random import Random
from typing import Any, Self, cast

from .projection_model import DST, DST_BASE, QB, RB, TE, WR, K, _solve_square

type Line = Mapping[int, float]
"""One player's stats. A stat left out has to read as zero, as in a Counter."""
type Team = Mapping[int, Line]
type ShortRuns = tuple[tuple[int, bool], ...]
"""For each third- or fourth-and-one designed run, the lead passer and
whether he carried the ball."""

type Credit = tuple[int, int, tuple[tuple[int, int], ...]]
type Kind = str | int | None
"""A group of players who share a mix of short and long gains."""

PASSER, RECEIVER, RUNNER, KICKER, DEFENSE = range(5)

# One side of each accounting identity, such as passing but not receiving yards.
# A box holds these for both teams, since e.g. a lead trades carries for
# opposing passes.
STATS = (0, 1, 3, 4, 20, 23, 24, 25, 64, 72, 84, 75)

# For each role, the first of four consecutive IDs for touchdowns by tens of yards
# up to 39, then the ID for 40 or more. The ID after that is for 50 or more, and a
# touchdown that long counts in both.
TOUCHDOWNS = {PASSER: (175, 15), RUNNER: (179, 35), RECEIVER: (183, 45)}
_DISTANCES = frozenset(
    stat
    for short, long in TOUCHDOWNS.values()
    for stat in (*range(short, short + 4), long, long + 1)
)

_OFFENSE = _DISTANCES | {0, 1, 3, 4, 20, 23, 24, 25, 42, 43, 53, 58, 64, 72}
SUPPLIED: Mapping[int, frozenset[int]] = {
    **dict.fromkeys((QB, RB, WR, TE), _OFFENSE),
    K: frozenset({*range(74, 89), *range(198, 204), 214, 215, 216}),
    DST: frozenset({95, 96, 99}),
}
"""The stats a draw can credit at each position. One it leaves out of a line is
a zero if it is here, and otherwise something the model does not follow."""

FORMAT = 1
"""Raise this when the fitted data's layout or the meaning of its values changes."""


class Next(IntEnum):
    """What a game in progress goes on with. The side with the ball is the one
    trying or kicking off, and for those two its spot and down mean nothing."""

    DOWN = 0
    TRY = 1
    KICKOFF = 2
    NOTHING = 3
    UNTIMED = 4
    """One last down after the period's time ran out on a foul by the defense."""


@dataclass(frozen=True, slots=True)
class Overtime:
    seconds: int
    possessions: tuple[int, ...]
    """The sides that have had the ball in it, in order, the one with it now last.
    A kick counts as the other side having it, even if that side loses it at once."""


@dataclass(frozen=True, slots=True)
class State:
    seconds: int  # regulation time remaining
    margin: int  # possession team minus opponent
    yardline: int  # distance to goal
    down: int
    distance: int
    own_timeouts: int
    other_timeouts: int
    overtime: Overtime | None = None
    """None until overtime kicks off, after which `seconds` is 0."""


@dataclass(frozen=True, slots=True)
class Opportunity:
    """One offensive down. Only an attempted pass has a passer, and the
    intended receiver can be known even on an incompletion."""

    drive: int
    passer: int = 0
    runner: int = 0
    target: int = 0
    sack: int = 0
    """The player sacked."""

    missing: frozenset[int] = frozenset()
    """Players of this offense believed hurt on this down."""

    distance: int = 0
    """Yards to go before the snap, or zero when unknown."""


@dataclass
class Snapshot:
    """Everything a draw may see. All pairs stay in home, away order."""

    key: str
    sides: tuple[Team, Team]  # full-game projections
    positions: Mapping[int, int]
    state: State | None
    offense: int | None  # which side has the ball
    score: tuple[int, int]
    recorded: tuple[Team, Team]
    recent_passers: tuple[tuple[int, ...], tuple[int, ...]] = ((), ())
    """Who threw each side's last three passes, oldest first. Reset on a QB return."""

    injuries: Mapping[int, int | None] = field(default_factory=dict)
    """Offensive snaps since an unresolved injury, or None if ruled out of this game."""

    unannounced: frozenset[int] = frozenset()
    """Injured players known only from a tag or a note, with nothing said in a play."""

    returned: frozenset[int] = frozenset()
    """Players seen back after an injury, even if the pool still lists them out."""

    questionable: frozenset[int] = frozenset()
    """Players Questionable on their club's final injury report who were limited in
    its last practice or missed it, whether or not they play."""

    opportunities: tuple[tuple[Opportunity, ...], tuple[Opportunity, ...]] = ((), ())
    """Each offense's downs in order, grouped by drive."""

    passer_start: tuple[int, int] = (0, 0)
    """Index of the first down after each offense's last QB return."""

    prior_passers: Team = field(default_factory=dict)
    """Each QB's latest ESPN projection of at least 15 attempts before this week."""

    prior_carries: Mapping[int, tuple[int, ...]] = field(default_factory=dict)
    """Yards to go on designed runs in earlier weeks with this club this season.
    Exclude games in which the runner threw a pass or took a sack. Distances
    need not be in play order."""

    short_runs: tuple[ShortRuns, ShortRuns] = ((), ())
    """Earlier weeks with each club this season."""


@dataclass(frozen=True, slots=True)
class Play:
    side: int
    starts_drive: bool
    # Each (role, allocation stat, ((stat, count), ...)) goes to one player
    # or defense. A completion has separate passer and receiver credits.
    credits: tuple[Credit, ...]


@dataclass(slots=True)
class Sample:
    plays: list[Play]
    start: int = 0
    first: int = 0  # the side with the ball at `start`, or home at kickoff


@dataclass
class Outcome:
    """Regulation stats still to come, without the recorded ones, and drives still
    to start. Player 0 holds the credits that went to nobody listed."""

    lines: tuple[dict[int, Counter[int]], dict[int, Counter[int]]]
    drives: tuple[int, int]
    hurt: frozenset[int] = frozenset()
    """The backs, receivers, and tight ends hurt in the simulated plays who did not
    come back."""


@dataclass(slots=True)
class History:
    """One historical game. `spots` and `clock` hold a value for each play.
    `kneels`, `blowout`, and `changes` hold play indices."""

    key: str
    spots: list[int]
    clock: list[int]
    kneels: set[int]
    blowout: set[int]
    changes: list[int | None]  # where each side first switched passers


@dataclass(slots=True)
class Continuation:
    sample: Sample
    box: array[int]
    history: History
    state: State | None
    kick: int | None = None  # distance of the field goal try later in this drive
    elapsed: int = 0  # seconds to the last eligible snap of this half


def _line(values: Mapping[int, float]) -> Line:
    # Counter's type allows only whole counts, and projections are fractional.
    return Counter(cast(Any, values))


def totals(lines: Team) -> Line:
    result: dict[int, float] = {}
    for line in lines.values():
        for stat, value in line.items():
            result[stat] = result.get(stat, 0) + value
    return _line(result)


def reconcile(lines: Team) -> Team:
    """Repair negative receiving TD forecasts while preserving positive ratios."""
    team = totals(lines)
    positive = sum(max(0, line[43]) for line in lines.values())
    if positive <= 0 and team[4] > 0:
        raise ValueError("No positive touchdown shares")
    if positive and any(line[43] < 0 for line in lines.values()):
        return {
            p: _line({**line, 43: max(0, line[43]) * team[4] / positive})
            for p, line in lines.items()
        }
    return lines


def weight(stats: Line, role: int, event: int) -> float:
    # The replay fixes the outcome. A TD catch, ordinary catch, and incomplete
    # target need mutually exclusive weights even though ESPN's counts overlap.
    if role == RECEIVER:
        if event == 53:
            return stats[53] - stats[43]
        if event == 58:
            return stats[58] - stats[53]
    if role == RUNNER and event == 23:
        return stats[23] - stats[25]
    return stats[event]


def defense(lines: Team) -> int | None:
    # Found by id, since some two-way players also have projected sacks.
    return next((p for p in lines if p < DST_BASE), None)


def field_goal(distance: int, made: int) -> Credit:
    # Each ESPN distance bracket has consecutive make, attempt, and miss IDs.
    # A kick of 50 or more counts in that bracket and in a narrower one.
    brackets = [74 if distance >= 50 else 77 if distance >= 40 else 80]
    if distance >= 50:
        brackets.append(201 if distance >= 60 else 198)
    return (
        KICKER,
        84,
        (
            (84, 1),
            (83, made),
            (85, 1 - made),
            *(
                credit
                for stat in brackets
                for credit in ((stat + 1, 1), (stat, made), (stat + 2, 1 - made))
            ),
            (216, distance),
            (214, distance * made),
            (215, distance * (1 - made)),
        ),
    )


def touchdown(role: int, yards: int) -> tuple[tuple[int, int], ...]:
    """The distance categories a touchdown counts in, beside the touchdown."""
    short, long = TOUCHDOWNS[role]
    if yards < 40:
        return ((short + yards // 10, 1),)
    return ((long, 1), (long + 1, 1)) if yards >= 50 else ((long, 1),)


def minute(state: State) -> int:
    return (state.seconds - 1) // 60


def box(lines: Iterable[Line]) -> tuple[float, ...]:
    return tuple(t[k] for t in lines for k in STATS)


def swap_sides[T](values: Sequence[T]) -> Sequence[T]:
    return [*values[len(STATS) :], *values[: len(STATS)]]


@dataclass
class Balance:
    """Weight paired boxes by a Gaussian density ratio conditioned on projections."""

    fit: list[tuple[float, float, float, float]]
    """Each column's projected mean, actual mean, spread, and slope."""
    cov: list[list[float]]
    penalty: list[list[float]]

    def shift(self, projected: Sequence[float]) -> list[float]:
        return [
            slope * (p - mean) / sd
            for p, (mean, _, sd, slope) in zip(projected, self.fit)
        ]

    def cost(self, path: Continuation) -> float:
        fraction = path.state.seconds / 3600 if path.state else 1
        z = [
            (value - fraction * mean) / sd
            for value, (_, mean, sd, _) in zip(path.box, self.fit)
        ]
        return 0.5 * sum(x * math.sumprod(row, z) for x, row in zip(z, self.penalty))

    def coefficients(self, projected: Sequence[float]) -> tuple[float, ...]:
        shift = self.shift(projected)
        z = _solve_square(self.cov, shift)
        return tuple(x / sd for x, (_, _, sd, _) in zip(z, self.fit))


def group(pos: int, line: Line, role: int) -> Kind:
    if role == RUNNER:
        return "mobile" if pos == QB and line[24] > 4 * line[23] else pos == QB
    if pos == WR:
        return "deep" if line[42] > 13 * line[53] else "short"
    return pos


def band(role: int, yards: int) -> int:
    return bisect_right((0, 4, 7, 12) if role == RUNNER else (1, 5, 10, 15, 25), yards)


@dataclass
class Gains:
    """Which projected roles account for short and long gains."""

    counts: Mapping[tuple[int, Kind], Counter[int]]
    unlisted: Mapping[int, float]
    """The share of targets (58) and carries (23) that went to players with no
    projected ones."""
    kneels: float
    """Kneels per team per game."""

    def ratio(self, role: int, bucket: int, kind: Kind) -> float:
        counts = self.counts.get((role, kind), Counter())
        all_gains = self.counts.get((role, None), Counter())
        if not all_gains[bucket]:
            return 1.0
        expected = all_gains[bucket] / all_gains.total()
        # Shrink sparse groups toward the overall mix with 100 extra plays.
        return (counts[bucket] / expected + 100) / (counts.total() + 100)


def distance(query: State, source: State) -> float:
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


@dataclass
class Kicks:
    """A logistic curve of field goals made by distance."""

    intercept: float = 0.0
    slope: float = 0.0

    def chance(self, yards: int) -> float:
        return 1 / (1 + math.exp(-self.intercept - self.slope * (yards - 40)))


def extra_point(play: Play) -> bool:
    return any(k == 87 for _, _, stats in play.credits for k, _ in stats)


def compatible_drive(path: Continuation, state: State) -> bool:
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


def live_paths(
    bins: Mapping[int | None, Sequence[Continuation]], state: State
) -> Collection[tuple[float, Continuation]]:
    best: dict[str, tuple[float, Continuation]] = {}
    middle = minute(state)
    for bucket in range(middle - 1, middle + 2):
        for path in bins.get(bucket, ()):
            source = path.state
            if source is None or (source.seconds > 1800) != (state.seconds > 1800):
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


def relocate(credits: tuple[Credit, ...], spot: int) -> Iterator[Credit]:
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
            if k not in _DISTANCES
        )
        if td and role in TOUCHDOWNS:
            values += touchdown(role, spot)
        yield role, event, values


class Model:
    def __init__(self, data: Mapping[str, Any]) -> None:
        """`data` is what the offline fit produced."""
        if data["format"] != FORMAT:
            raise ValueError(
                f"fitted data has format {data['format']}, and this code reads {FORMAT}"
            )
        gains = data["gains"]
        self.gains = Gains(
            {
                (role, kind): Counter(dict(counts))
                for role, kind, counts in gains["counts"]
            },
            dict(gains["unlisted"]),
            gains["kneels"],
        )
        self.kicks = Kicks(*data["kicks"])
        self.balance = Balance(**data["balance"])
        plays = [
            Play(
                side,
                starts_drive,
                tuple(
                    (role, event, tuple((stat, count) for stat, count in stats))
                    for role, event, stats in credits
                ),
            )
            for side, starts_drive, credits in data["plays"]
        ]
        self.bins: defaultdict[int | None, list[Continuation]] = defaultdict(list)
        for game in data["games"]:
            self._index(game, [plays[i] for i in game["plays"]])

    def _index(self, game: Mapping[str, Any], plays: list[Play]) -> None:
        """Add a continuation from kickoff and from each recorded down."""
        history = History(
            game["key"],
            game["spots"],
            game["clock"],
            set(game["kneels"]),
            set(game["blowout"]),
            game["changes"],
        )
        downs = {i: down for i, *down in game["downs"]}
        kicks = dict(game["kicks"])
        remaining = [0] * (2 * len(STATS))
        columns = {stat: i for i, stat in enumerate(STATS)}
        kick = None
        latest: dict[bool, int] = {}
        for i in reversed(range(len(plays))):
            play = plays[i]
            for role, _, stats in play.credits:
                side = play.side ^ (role == DEFENSE)
                for stat, count in stats:
                    if stat in columns:
                        remaining[side * len(STATS) + columns[stat]] += count
            kick = kicks.get(i, kick)
            if i in downs:
                margin, *rest = downs[i]
                state = State(history.clock[i], margin, history.spots[i], *rest)
                last = latest.setdefault(state.seconds > 1800, state.seconds)
                self.bins[minute(state)].append(
                    Continuation(
                        Sample(plays, i, play.side),
                        array("h", remaining),
                        history,
                        state,
                        kick,
                        state.seconds - last,
                    )
                )
            if play.starts_drive:
                kick = None
        self.bins[None].append(
            Continuation(Sample(plays), array("h", remaining), history, None)
        )

    def prepare(
        self, snapshot: Snapshot, unavailable: Collection[int] = ()
    ) -> "Forecast":
        return Forecast(self, snapshot, unavailable)

    def predict(self, snapshot: Snapshot, runs: int, seed: int) -> Iterator[Outcome]:
        forecast = self.prepare(snapshot)
        for run in range(runs):
            yield forecast.draw(run, seed)


def load() -> Model:
    fitted = files("fantasy_engine").joinpath("nfl_model.json.xz").read_bytes()
    return Model(json.loads(lzma.decompress(fitted)))


class Roster:
    def __init__(
        self,
        lines: Team,
        positions: Mapping[int, int],
        recorded: Team,
        inactive: Collection[int],
        gains: Gains,
        recent: tuple[int, ...],
    ) -> None:
        self.lines = {
            p: line for p, line in reconcile(lines).items() if p not in inactive
        }
        dst = defense(self.lines)
        if dst is None:
            raise ValueError("A team defense is required")
        self.dst = dst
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
            qb = self.lines[self.passer]
            carries = max(qb[25], qb[23] - gains.kneels)
            self.lines[self.passer] = _line({**qb, 23: carries})
        self.kicker = max(self.lines, key=lambda p: self.lines[p][84])
        if self.lines[self.kicker][84] <= 0:
            self.kicker = 0
        self.gains = gains
        self.remainder: dict[int, float] = {}
        self.roles: dict[int, list[int]] = {}
        self.rates: dict[tuple[int, int], tuple[float, float]] = {}
        for role, stat in ((RECEIVER, 58), (RUNNER, 23)):
            players = sorted(p for p, v in self.lines.items() if v[stat] > 0)
            total = sum(self.lines[p][stat] for p in players)
            seen = sum(v[stat] for v in recorded.values())
            self.roles[role] = players
            self.remainder[role] = gains.unlisted[stat]
            # Each gamma multiplier starts with mean one. Observed touches
            # add to its shape and expected touches so far add to its rate.
            for p in players:
                pos = positions[p]
                strength = 90 if role == RECEIVER else 55 if pos == QB else 17
                shape = strength * self.lines[p][stat] / total
                got = recorded[p][stat] if p in recorded else 0
                self.rates[role, p] = (shape + got, shape * (1 + seen / strength))
        self.weights: dict[tuple[int, int, int | None], list[float]] = {}

    def resting(self, u: float) -> set[int | None]:
        """Who sits during a blowout, given a uniform draw."""
        if u < 0.15:
            return self.receivers | {self.lead}
        return {self.lead} if u < 0.45 else set()

    def touches(self, rng: Random) -> dict[tuple[int, int], float]:
        return {
            key: rng.gammavariate(shape, 1 / scale)
            for key, (shape, scale) in self.rates.items()
        }

    def choose(
        self,
        rng: Random,
        role: int,
        event: int,
        stats: tuple[tuple[int, int], ...],
        factors: Mapping[tuple[int, int], float],
        sub: bool,
        rest: Collection[int | None],
        cumulative: dict[tuple[tuple[int, int, int | None], bool], list[float]],
    ) -> int:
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


def sample_weights(scores: Sequence[float]) -> list[float]:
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
    def __init__(
        self, model: Model, snapshot: Snapshot, inactive: Collection[int]
    ) -> None:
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
        self._inactive = frozenset(inactive)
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
        self.paths: list[Continuation] = []
        scores = []
        for cost, path in pool:
            coefficients = swapped if path.sample.first != self.offense else beta
            self.paths.append(path)
            scores.append(
                math.sumprod(coefficients, path.box)
                - model.balance.cost(path)
                - 0.5 * cost
            )
        self.weights = sample_weights(scores)

    def _roster(self, side: int) -> Roster:
        return Roster(
            self._snapshot.sides[side],
            self.positions,
            self.recorded[side],
            self._inactive,
            self._gains,
            self._snapshot.recent_passers[side],
        )

    def without(self, absent: Collection[int]) -> Self:
        """Redistribute player credits while keeping the sampled plays fixed."""
        other = copy(self)
        other._inactive = self._inactive.union(absent)
        other.rosters = [
            self.rosters[i] if lines.keys().isdisjoint(absent) else other._roster(i)
            for i, lines in enumerate(self._snapshot.sides)
        ]
        return other

    def draw(self, run: int, seed: int = 0) -> Outcome:
        if self.state and self.state.seconds == 0:
            home, away = ({r.dst: Counter[int]()} for r in self.rosters)
            return Outcome((home, away), (0, 0))
        # Each side and role draws from its own stream, so changing one roster leaves
        # the sampled plays and the other team's credits as they were.
        prefix = f"{seed}/{self.key}/{run}"
        path = Random(prefix + "/game").choices(self.paths, cum_weights=self.weights)[0]
        sample = path.sample
        flip = sample.first ^ self.offense
        lines: tuple[defaultdict[int, Counter[int]], ...] = (
            defaultdict(Counter),
            defaultdict(Counter),
        )
        drives = [0, 0]
        cumulative: tuple[
            dict[tuple[tuple[int, int, int | None], bool], list[float]], ...
        ] = ({}, {})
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
        offset = 0
        expiry = None
        if self.state and path.state:
            offset = self.state.yardline - path.state.yardline
            if self.state.seconds <= 60:
                expiry = path.state.seconds - self.state.seconds
        for i in range(sample.start, len(sample.plays)):
            play = sample.plays[i]
            if (
                expiry is not None
                and i > sample.start
                and path.history.clock[i] <= expiry
                and not extra_point(play)
            ):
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
                if opening and self.state
                else i in path.history.blowout
            )
            credits: Iterable[Credit] = play.credits
            if opening and play.credits:
                if play.credits[0][0] == KICKER and path.kick is not None:
                    yards = path.kick + offset
                    made = Random(prefix + "/kick").random() < self.kicks.chance(yards)
                    credits = (field_goal(yards, int(made)),)
                elif path.history.spots[i]:
                    spot = max(1, min(99, path.history.spots[i] + offset))
                    credits = relocate(play.credits, spot)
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
        return Outcome((dict(lines[0]), dict(lines[1])), (drives[0], drives[1]))
