"""Resample whole games so calibration preserves the sequence of plays."""

from dataclasses import dataclass
from functools import cached_property

import _fantasy_snaps  # type: ignore[import-not-found]
import numpy as np

from .parameters import Array

# A run's block and slot must survive appending, slicing, or reordering a request.
BLOCK = 256
type Plays = tuple[Array, Array]
# The two orders below match Game::record and the native play type enum.
(
    TEAM,
    HALF,
    CLOCK,
    LEAD,
    DOWN,
    NEED,
    SPOT,
    DRIVE,
    KIND,
    GAIN,
    TD,
    FUMBLE,
    LOST,
    SPECIAL,
    DISTANCE,
    MADE,
    PASSER,
    AGAINST,
) = range(18)
STARTER, RELIEF, RESTING = range(3)
(
    RUSH,
    CATCH,
    MISS,
    PICK,
    SACK,
    SCRAMBLE,
    PUNT,
    FG,
    KNEEL,
    SPIKE,
    PENALTY,
    TRY,
    KICKOFF,
) = range(13)
"""A kickoff is the kicking side's play, as a punt is. AGAINST holds the stat of
what the side without the ball scores on a play."""


KICKED = (0, 97)
"""SPECIAL on a try that was kicked, and on any kick that was blocked."""


def metrics(i: Array, z: Array, n: int) -> Array:
    typ = z[:, 8]
    g = z[:, 9]
    td = z[:, 10]
    k = 2 * i + z[:, 0]

    def add(v: Array) -> Array:
        return np.bincount(k, weights=v, minlength=2 * n)

    return np.column_stack(
        [
            add(((typ >= 1) & (typ <= 3)) | (typ == 9)),
            add((typ == 1) * g),
            add((typ == 1) * td),
            add(typ == 3),
            add(typ == 4),
            add(np.isin(typ, [0, 5, 8])),
            add(np.isin(typ, [0, 5, 8]) * g),
            add((typ <= 5) * (typ != 1) * td),
            add(typ == 7),
            add((typ == 7) * z[:, 15]),
            add((typ == 7) * (z[:, 14] >= 50) * z[:, 15]),
            add((typ == TRY) * np.isin(z[:, SPECIAL], KICKED) * (z[:, MADE] == 0)),
        ]
    ).reshape(n, 2, 12)


def learn(z: Array, tied: Array, target: float) -> tuple[Array, float]:
    # Penalized moment matching on an independent sample. A separate
    # intercept controls the chance of a regulation tie.
    w = np.ones(len(z)) / len(z)
    beta = np.zeros(z.shape[1])
    premium = 0.0
    for _ in range(4):
        u = w @ z
        deriv = (z.T * w) @ z - np.outer(u, u)
        beta -= np.linalg.solve(deriv + 0.22 * np.eye(len(u)), u + 0.22 * beta)
        w = np.exp((z @ beta).clip(-4, 4))
        if tied.any() and not tied.all():
            a = target / w[tied].sum()
            b = (1 - target) / w[~tied].sum()
            premium = np.log(a / b)
            w[tied] *= a
            w[~tied] *= b
        w /= w.sum()
    return beta, float(premium)


@dataclass
class Matchup:
    table: bytes
    goals: Array
    scores: Array
    tie: float
    pace: Array
    scramble: Array
    kicks: bytes
    season: int
    stream: int

    def raw(
        self,
        n: int,
        state: Array,
        seed: int,
        block: int,
        shifts: Array | None = None,
        changes: Array | None = None,
    ) -> tuple[Array, Array, Array]:
        key = int(
            np.random.SeedSequence([self.stream, seed, block]).generate_state(
                1, dtype=np.uint64
            )[0]
        )
        if shifts is None or changes is None:
            # The pregame calibration sample has no substitutions.
            shifts = np.zeros(29)
            changes = np.zeros((n, 2, 2), np.int32)
        results, plays = _fantasy_snaps.simulate(
            n,
            key,
            self.table,
            np.r_[self.goals.ravel(), self.pace, self.scramble, shifts].tobytes(),
            self.kicks,
            state.tobytes(),
            changes.tobytes(),
        )
        scores = np.frombuffer(results, dtype=np.int32).reshape(n, 5)
        i = np.repeat(np.arange(n), scores[:, 0])
        return i, np.frombuffer(plays, dtype=np.int16).reshape(-1, AGAINST + 1), scores

    def features(self, i: Array, z: Array, scores: Array) -> Array:
        a = metrics(i, z, len(scores))
        sd = np.array([10, 115, 2, 1.3, 1.9, 9, 68, 1.1, 1.4, 1.3, 0.75, 0.5])
        return np.column_stack(
            [
                ((a - self.goals) / sd).reshape(len(scores), -1),
                (scores[:, 3:5] - self.scores) / 8,
            ]
        )

    @cached_property
    def calibration(self) -> tuple[Array, float]:
        i, z, q = self.raw(1536, kickoff(self.season, True), 53109, 0)
        return learn(self.features(i, z, q), q[:, 1] == q[:, 2], self.tie)

    def paths(
        self,
        state: Array,
        seconds: int,
        block: int,
        seed: int,
        shifts: Array,
        changes: Array,
    ) -> tuple[Plays, Array]:
        """A block of games, and the home and away score each one ends on."""
        i, z, q = self.raw(BLOCK * 2, state, seed, block, shifts, changes)
        beta, tie = self.calibration
        adj = self.features(i, z, q) @ beta + tie * (q[:, 1] == q[:, 2])
        w = np.exp(np.clip((adj - adj.mean()) * min(1, seconds / 1800), -3, 3))
        rng = np.random.default_rng([self.stream, seed, block, 9])
        # Shuffle the weight intervals so a partial block samples the whole pool.
        selected = np.searchsorted(
            w.cumsum(), (rng.permutation(BLOCK) + rng.random(BLOCK)) * w.sum() / BLOCK
        )
        counts = q[:, 0]
        starts = counts.cumsum() - counts
        sizes = counts[selected]
        slot = np.repeat(np.arange(BLOCK), sizes)
        source = np.repeat(
            starts[selected] - (sizes.cumsum() - sizes), sizes
        ) + np.arange(len(slot))
        return (slot, z[source]), q[selected, 3:]


def kickoff(season: int, overtime: bool) -> Array:
    return np.array(
        [season, -1, 0, -1, 0, 65, 1, 10, 0, 0, 3, 3, 0, 0, 0, overtime, 0, 0], np.int32
    )
