"""Forecast remaining regular-season stats from kickoff or a live down."""

import hashlib
from collections import Counter
from collections.abc import Collection, Iterator, Mapping
from copy import copy
from functools import lru_cache

import numpy as np

from ..nfl_draws import Absences
from ..nfl_model import Next, Outcome, Snapshot
from ..projection_model import DST, QB, RB, TE, WR, K
from .allocate import Columns, allocate
from .parameters import Array, parameters
from .passer import scramble_shift
from .roster import Roster
from .simulation import BLOCK, Matchup, Plays, kickoff
from .targets import accuracy, strengths

_OFFENSE = frozenset({0, 1, 3, 4, 19, 20, 23, 24, 25, 26, 42, 43, 44, 53, 58})
SUPPLIED: Mapping[int, frozenset[int]] = {
    **dict.fromkeys((QB, RB, WR, TE), _OFFENSE | {62, 63, 64, 68, 72, 101, 102, 105}),
    K: frozenset({*range(74, 89), *range(198, 204), 214, 215, 216}),
    DST: frozenset({*range(93, 100), *range(101, 106), 120, 127, 206, 209}),
}
"""The stats a draw can credit in full at each position. No defense has scored a
one-point safety, 209, so none is drawn and its zero is the forecast."""


_FITTED = {"LAR": "LA", "WSH": "WAS"}
"""The clubs the fitted data abbreviates otherwise than ESPN does."""


@lru_cache(maxsize=64)
def _matchup(
    year: int,
    season: int,
    clubs: tuple[str, str],
    home: bool,
    stream: int,
    inputs: bytes,
) -> Matchup:
    fit, table = parameters(year)
    team, defense, qb = np.frombuffer(inputs, dtype=float).reshape(3, 2, 218)
    goals, scores, tie = strengths(fit, team, defense, qb, home)
    pace = dict(fit["pace"])
    return Matchup(
        table,
        goals,
        scores,
        tie,
        np.array([float(pace.get(_FITTED.get(c, c), 0)) for c in clubs]),
        np.array([scramble_shift(line[23], line[24]) for line in qb]),
        accuracy(team, fit),
        season,
        stream,
    )


class Forecast:
    def __init__(
        self,
        snapshot: Snapshot,
        *,
        season: int,
        week: int,
        clubs: tuple[str, str] = ("", ""),
        neutral: bool = False,
        receives_second: int | None = None,
        running: bool = False,
        play_clock: int = 40,
        snap_running: bool = False,
        overtime: bool = True,
        up_next: Next = Next.DOWN,
    ):
        if season < 2022 or not 1 <= week <= 18:
            raise ValueError("Expected a regular season game from 2022 onward")
        self.key = snapshot.key
        self.positions = {
            p: snapshot.positions[p] for side in snapshot.sides for p in side
        }
        self.recorded = tuple(
            {p: {k: int(v) for k, v in line.items()} for p, line in side.items()}
            for side in snapshot.recorded
        )
        self.week = week
        self.inactive = frozenset(
            pid for pid, wait in snapshot.injuries.items() if wait is None
        )
        # Keep the pre-2022 fit fixed throughout the 2022 to 2025 backtest.
        year = 2026 if season >= 2026 else 2022
        self.fit, _ = parameters(year)
        self.rosters = (Roster(snapshot, 0, self.fit), Roster(snapshot, 1, self.fit))
        stream = int.from_bytes(
            hashlib.blake2s(self.key.encode(), digest_size=8).digest(), "little"
        )
        # Only pregame inputs belong in the calibration cache key.
        inputs = np.stack(
            [[r.team, r.defense, r.projections[0]] for r in self.rosters], axis=1
        )
        self.matchup = _matchup(
            year, season, clubs, not neutral, stream, inputs.tobytes()
        )
        self.state = kickoff(season, overtime)
        self.seconds = 3600
        self.over = False
        st = snapshot.state
        if st is not None:
            if snapshot.offense not in (0, 1) or not 0 <= st.seconds <= 3600:
                raise ValueError("Invalid possession or regulation clock")
            if (
                snapshot.score[snapshot.offense] - snapshot.score[1 - snapshot.offense]
                != st.margin
            ):
                raise ValueError("Score and possession margin disagree")
            extra = st.overtime
            if extra and (st.seconds or extra.possessions[-1:] != (snapshot.offense,)):
                raise ValueError("Overtime disagrees with the clock or possession")
            self.seconds = st.seconds
            self.over = up_next == Next.NOTHING or (
                extra is None
                and not st.seconds
                and up_next not in (Next.TRY, Next.UNTIMED)
                and not (overtime and st.margin == 0)
            )
            # A try or a down left when the first half runs out still belongs to it.
            second = st.seconds < 1800 or (
                st.seconds == 1800 and up_next not in (Next.TRY, Next.UNTIMED)
            )
            self.state[1:15] = [
                2 if extra else int(second),
                extra.seconds if extra else st.seconds - 1800 * int(not second),
                -1 if receives_second is None else receives_second,
                snapshot.offense,
                st.yardline,
                st.down,
                st.distance,
                *snapshot.score,
                st.own_timeouts,
                st.other_timeouts,
                running,
                play_clock,
                snap_running,
            ]
            self.state[16] = up_next
            self.state[17] = len(extra.possessions) - 1 if extra else 0

    def without(self, absent: Collection[int]) -> "Forecast":
        result = copy(self)
        result.inactive = self.inactive.union(absent)
        return result

    def paths(self, index: int, seed: int) -> Plays:
        return self._games(index, seed)[0]

    def scores(self, runs: range, seed: int) -> Array:
        """Each run's final score, home then away, counting the points already on
        the board. A run is the same game here as in the draws of its stats."""
        if self.over:
            return np.tile(self.state[8:10], (len(runs), 1))
        numbers = np.asarray(runs)
        blocks, place = np.unique(numbers // BLOCK, return_inverse=True)
        drawn = np.stack([self._games(int(b), seed)[1] for b in blocks])
        scores: Array = drawn[place, numbers % BLOCK]
        return scores

    def _games(self, index: int, seed: int) -> tuple[Plays, Array]:
        """Sample the return delay and any later departure before playing each game."""
        n = BLOCK * 2
        rng = np.random.default_rng([self.matchup.stream, seed, index, 913])
        # Per team, store downs until return and regulation seconds left at
        # departure. A wait of 384 spans the entire snap buffer.
        changes = np.zeros((n, 2, 2), np.int32)
        exits = self.fit["exits"]
        count = max(1, int(np.searchsorted(exits, self.seconds)))
        changes[:, :, 1] = rng.choice(exits[:count], (n, 2))
        for side, roster in enumerate(self.rosters):
            if roster.replaced:
                changes[:, side, 0] = 384
            elif 0 in roster.returns:
                missed, chances = roster.returns[0]
                # Stratify the four delays across the candidate games.
                u = (rng.permutation(n) + rng.random(n)) / n
                delays = np.array([0, max(0, 1 - missed), max(0, 5 - missed), 384])
                changes[:, side, 0] = delays[np.searchsorted(chances.cumsum(), u)]
        shifts = np.r_[
            self.rosters[0].shift,
            self.rosters[1].shift,
            # The last three terms vanish with the quality input fixed at zero.
            self.fit["qb"][:17],
            self.fit["cal"],
            self.week,
        ]
        return self.matchup.paths(
            self.state, self.seconds, index, seed, shifts, changes
        )

    def _block(
        self, index: int, seed: int, absent: dict[int, Array]
    ) -> tuple[tuple[Columns, Columns], Array, Array]:
        if self.over:
            home, away = self.rosters
            return (
                ({home.dst: {}}, {away.dst: {}}),
                np.zeros((BLOCK, 2), np.int16),
                np.zeros((BLOCK, len(home.ids) + len(away.ids)), bool),
            )
        plays = self.paths(index, seed)
        sides = []
        drives = []
        hurt = []
        for pid in self.inactive:
            absent[pid] = np.ones(BLOCK, bool)
        for side, roster in enumerate(self.rosters):
            rng = np.random.default_rng([self.matchup.stream, seed, index, side, 982])
            columns, counts, left = allocate(
                plays,
                side,
                roster,
                self.fit,
                self.seconds,
                self.state[1] < 0,
                absent,
                rng,
            )
            sides.append(columns)
            drives.append(counts)
            hurt.append(left)
        return (sides[0], sides[1]), np.column_stack(drives), np.column_stack(hurt)

    def draw_batch(
        self, runs: range, seed: int, absent: Absences
    ) -> tuple[Columns, Array]:
        """Fill consecutive runs without regrouping or redrawing for absences."""
        if runs.step != 1 or runs.start < 0:
            raise ValueError("Expected consecutive nonnegative run IDs")
        stats: Columns = {}
        drives = np.empty((len(runs), 2), np.int16)
        for index in range(runs.start // BLOCK, (runs.stop + BLOCK - 1) // BLOCK):
            first = index * BLOCK
            start = max(first, runs.start)
            end = min(first + BLOCK, runs.stop)
            dest = slice(start - runs.start, end - runs.start)
            source = slice(start - first, end - first)
            inactive = {}
            for p, sits in absent.items():
                inactive[p] = np.zeros(BLOCK, bool)
                inactive[p][source] = sits[dest]
            sides, counts, _ = self._block(index, seed, inactive)
            drives[dest] = counts[source]
            for side in sides:
                for pid, line in side.items():
                    if not pid:
                        continue
                    columns = stats.setdefault(pid, {})
                    for stat, v in line.items():
                        if stat not in columns:
                            columns[stat] = np.zeros(len(runs), np.int16)
                        columns[stat][dest] = v[source]
        return stats, drives

    def outcomes(self, runs: range, seed: int) -> Iterator[Outcome]:
        previous = -1
        ids = np.concatenate([r.ids for r in self.rosters])
        for run in runs:
            block, slot = divmod(run, BLOCK)
            if block != previous:
                sides, drives, hurt = self._block(block, seed, {})
                previous = block
            lines = []
            for side in sides:
                team = {}
                for pid, stats in side.items():
                    credits = Counter(
                        {key: int(v[slot]) for key, v in stats.items() if v[slot]}
                    )
                    if credits or pid < 0:
                        team[pid] = credits
                lines.append(team)
            yield Outcome(
                (lines[0], lines[1]),
                (int(drives[slot, 0]), int(drives[slot, 1])),
                frozenset(ids[hurt[slot]].tolist()),
            )

    def draw(self, run: int, seed: int = 0) -> Outcome:
        return next(self.outcomes(range(run, run + 1), seed))
