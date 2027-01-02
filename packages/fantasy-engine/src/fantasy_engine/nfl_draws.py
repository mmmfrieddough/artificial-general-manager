"""Joint NFL outcomes, indexed by game and run, independent of fantasy leagues."""

from collections.abc import Collection, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Protocol, Self, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from .nfl_scoring import DERIVED

type Counts = NDArray[np.int16]
type Lines = Sequence[Mapping[int, Mapping[int, int]]]


class Outcome(Protocol):
    """Stats for the rest of the game, excluding those already recorded."""

    @property
    def lines(self) -> Lines: ...


class Forecast(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def positions(self) -> Mapping[int, int]: ...
    @property
    def recorded(self) -> Lines: ...

    def without(self, absent: frozenset[int]) -> Self: ...
    def draw(self, run: int, seed: int) -> Outcome: ...


def uniform(key: str, runs: range) -> NDArray[np.float64]:
    """One number from 0 to 1 for each run, the same for a run however they are cut."""
    # Slices align because each float64 draw takes one PCG64 step.
    bitgen = np.random.PCG64(int.from_bytes(key.encode(), "big")).advance(runs.start)
    return np.random.Generator(bitgen).random(len(runs))


def _absences(
    week: int, chances: Mapping[int, float], runs: range, seed: int
) -> dict[int, NDArray[np.bool_]]:
    out = {}
    for pid, chance in chances.items():
        if not 0 <= chance <= 1:
            raise ValueError(f"invalid sit chance for {pid}")
        if chance == 1:
            out[pid] = np.ones(len(runs), dtype=bool)
        else:
            out[pid] = uniform(f"{seed}/{week}/{pid}", runs) < chance
    return out


type Absences = Mapping[int, NDArray[np.bool_]]


@runtime_checkable
class BatchForecast(Protocol):
    """Generate remaining credits directly in run order, honoring each run's absences."""

    def draw_batch(
        self, runs: range, seed: int, absent: Absences
    ) -> tuple[dict[int, dict[int, Counts]], Counts]: ...


@dataclass(frozen=True, slots=True)
class Branch[T]:
    """What stands in the runs where all of `playing` play and all of `sitting` sit.
    Of several, the first that fits a run counts."""

    playing: frozenset[int]
    sitting: frozenset[int]
    value: T

    @property
    def deciding(self) -> frozenset[int]:
        return self.playing | self.sitting

    def fits(self, absent: AbstractSet[int]) -> bool:
        return self.sitting <= absent and not self.playing & absent


class _Batched(Forecast, BatchForecast, Protocol): ...


@dataclass(frozen=True)
class SplitForecast:
    """One game drawn from different projections depending on who plays. Every
    forecast has the same players and record."""

    options: tuple[Branch[_Batched], ...]
    otherwise: _Batched

    @property
    def key(self) -> str:
        return self.otherwise.key

    @property
    def positions(self) -> Mapping[int, int]:
        return self.otherwise.positions

    @property
    def recorded(self) -> Lines:
        return self.otherwise.recorded

    def without(self, absent: frozenset[int]) -> Self:
        fits = next((one.value for one in self.options if one.fits(absent)), None)
        return replace(
            self, options=(), otherwise=(fits or self.otherwise).without(absent)
        )

    def draw(self, run: int, seed: int) -> Outcome:
        return self.without(frozenset()).otherwise.draw(run, seed)

    def draw_batch(
        self, runs: range, seed: int, absent: Absences
    ) -> tuple[dict[int, dict[int, Counts]], Counts]:
        n = len(runs)
        stats: dict[int, dict[int, Counts]] = {}
        drives = np.zeros((n, 2), dtype=np.int16)
        left = np.ones(n, dtype=bool)
        never = np.zeros(n, dtype=bool)
        for one in (*self.options, Branch(frozenset(), frozenset(), self.otherwise)):
            mine = left.copy()
            for player in one.playing:
                mine &= ~absent.get(player, never)
            for player in one.sitting:
                mine &= absent.get(player, never)
            left &= ~mine
            if not mine.any():
                continue
            drawn, counts = one.value.draw_batch(runs, seed, absent)
            drives[mine] = counts[mine]
            for player, line in drawn.items():
                columns = stats.setdefault(player, {})
                for stat, values in line.items():
                    if stat not in columns:
                        columns[stat] = np.zeros(n, dtype=np.int16)
                    columns[stat][mine] = values[mine]
        return stats, drives


def absence_patterns(
    out: Absences, n: int
) -> Iterator[tuple[frozenset[int], NDArray[np.intp]]]:
    """Run indices for each distinct set of absences."""
    ids = sorted(out)
    if not ids:
        yield frozenset(), np.arange(n)
        return
    rows = np.column_stack([out[p] for p in ids])
    # Most runs have nobody out, and sorting them with the rest takes longer.
    anybody = rows.any(axis=1)
    if not anybody.all():
        yield frozenset(), np.flatnonzero(~anybody)
    if not anybody.any():
        return
    where = np.flatnonzero(anybody)
    patterns, inverse = np.unique(rows[where], axis=0, return_inverse=True)
    for i, row in enumerate(patterns):
        yield (
            frozenset(p for p, sits in zip(ids, row) if sits),
            where[inverse.ravel() == i],
        )


@dataclass(frozen=True, eq=False)
class GameDraws:
    """Full-game totals in batch run order. Missing stat columns count as zero,
    and none holds a category worked out from the others."""

    positions: Mapping[int, int]
    stats: Mapping[int, Mapping[int, Counts]]
    chances: Mapping[int, float]
    absent: Absences
    drives: Counts | None
    """Remaining drive counts in home, away order when the forecast supplies them."""

    def count(self, player: int, stat: int) -> Counts | None:
        """His final count of a stat, worked out from his totals where it follows
        from them, or None where nothing it takes was recorded or drawn."""
        line = self.stats[player]
        if (derived := DERIVED.get(stat)) is None:
            return line.get(stat)
        parts = [line[k] * times for k, times in derived.terms.items() if k in line]
        if not parts:
            # Read as zero, a missing total would land in a band such as a shutout.
            return None
        total = np.sum(parts, axis=0, dtype=np.int16)
        if derived.band is None:
            return np.maximum(total, 0) // derived.size
        low, high = derived.band
        return ((low <= total) & (total <= high)).astype(np.int16)

    def arrays(self) -> Iterator[Counts | NDArray[np.bool_]]:
        for stats in self.stats.values():
            yield from stats.values()
        yield from self.absent.values()
        if self.drives is not None:
            yield self.drives


@dataclass(frozen=True)
class NFLBatch:
    runs: range
    seed: int
    weeks: Mapping[int, Mapping[str, GameDraws]]

    def replace_game(
        self, week: int, game: Forecast, *, sits: Mapping[int, float] | None = None
    ) -> Self:
        """Redraw one game on the same runs, sharing the others.

        Supplying sits replaces all sit probabilities for this game.
        """
        games = self.weeks[week]
        old = games[game.key]
        _check_players(
            game, {p for g in games.values() if g is not old for p in g.positions}
        )
        chances = old.chances if sits is None else sits
        changed = _draw(week, game, chances, self.runs, self.seed)
        updated = MappingProxyType({**games, game.key: changed})
        return type(self)(
            self.runs, self.seed, MappingProxyType({**self.weeks, week: updated})
        )


def _check_players(game: Forecast, seen: set[int]) -> None:
    if seen.intersection(game.positions):
        raise ValueError(f"player has multiple games in week including {game.key}")


def recorded_counts(
    recorded: Sequence[Mapping[int, Mapping[int, float]]],
    players: Collection[int],
    n: int,
) -> dict[int, dict[int, Counts]]:
    """Each player's totals on record, the same in all of `n` runs."""
    # Both recorded and simulated lines can include unassigned team credits.
    stats: dict[int, dict[int, Counts]] = {p: {} for p in players}
    for side in recorded:
        for p, line in side.items():
            if p not in stats:
                continue
            for stat, count in line.items():
                if stat in DERIVED:
                    continue
                stats[p][stat] = np.full(n, count, dtype=np.int16)
    return stats


def _draw(
    week: int, game: Forecast, sits: Mapping[int, float], runs: range, seed: int
) -> GameDraws:
    positions = dict(game.positions)
    chances = {p: sits[p] for p in positions if sits.get(p)}
    out = _absences(week, chances, runs, seed)
    stats = recorded_counts(game.recorded, positions, len(runs))
    drives = None
    if isinstance(game, BatchForecast):
        remaining, drives = game.draw_batch(runs, seed, out)
        for player, columns in remaining.items():
            line = stats[player]
            for stat, values in columns.items():
                if stat in line:
                    line[stat] += values
                else:
                    line[stat] = values
    else:
        for absent, indices in absence_patterns(out, len(runs)):
            forecast = game.without(absent) if absent else game
            for index in indices:
                result = forecast.draw(runs[index], seed)
                if (counts := getattr(result, "drives", None)) is not None:
                    if drives is None:
                        drives = np.zeros((len(runs), 2), dtype=np.int16)
                    drives[index] = counts
                for side in result.lines:
                    for player, credits in side.items():
                        if player not in stats:
                            continue
                        line = stats[player]
                        for stat, count in credits.items():
                            if stat not in line:
                                line[stat] = np.zeros(len(runs), dtype=np.int16)
                            line[stat][index] += count

    draws = GameDraws(
        MappingProxyType(positions),
        MappingProxyType({p: MappingProxyType(v) for p, v in stats.items()}),
        MappingProxyType(chances),
        MappingProxyType(out),
        drives,
    )
    # A later league or live refresh must see exactly the same sample.
    for column in draws.arrays():
        column.flags.writeable = False
    return draws


def draw_nfl(
    games: Mapping[int, Sequence[Forecast]],
    *,
    runs: int,
    seed: int,
    start: int = 0,
    sits: Mapping[int, Mapping[int, float]] | None = None,
) -> NFLBatch:
    """Draw the supplied schedule. Sit probabilities are keyed by week and player.
    Players with no sit probability supplied are available on every run.
    """
    if start < 0 or runs < 1:
        raise ValueError("need a nonnegative start and at least one run")
    numbers = range(start, start + runs)
    weeks: dict[int, Mapping[str, GameDraws]] = {}
    keys: set[str] = set()
    for week, slate in games.items():
        seen: set[int] = set()
        results = {}
        chances = sits.get(week, {}) if sits is not None else {}
        for game in slate:
            if game.key in keys:
                raise ValueError(f"duplicate NFL game {game.key}")
            keys.add(game.key)
            _check_players(game, seen)
            seen.update(game.positions)
            results[game.key] = _draw(week, game, chances, numbers, seed)
        weeks[week] = MappingProxyType(results)
    return NFLBatch(numbers, seed, MappingProxyType(weeks))
