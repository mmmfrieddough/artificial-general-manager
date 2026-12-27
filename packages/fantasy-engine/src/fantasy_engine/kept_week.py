"""One week's NFL games, drawn a block of runs at a time and kept, so that a
change to one game redraws that game alone."""

import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from itertools import batched
from types import MappingProxyType

from .game_season import ScoredBatch, Vector, _score_game
from .nfl_draws import Forecast, GameDraws, NFLBatch, _draw
from .play_by_play.simulation import BLOCK
from .scoring import ScoringRule
from .workers import Workers


@dataclass(frozen=True)
class _Game[T]:
    inputs: T
    forecast: Forecast
    sits: Mapping[int, float]


def _runs(index: int) -> range:
    return range(index * BLOCK, (index + 1) * BLOCK)


def _simulate[T](
    prepare: Callable[[T], Forecast],
    inputs: T,
    week: int,
    seed: int,
    index: int,
    sits: Mapping[int, float],
    rules: Mapping[int, ScoringRule],
) -> tuple[GameDraws, dict[int, Vector]]:
    # Prepare and score here to keep fitted tables and full stat lines
    # out of the process pool's messages.
    game = _draw(week, prepare(inputs), sits, _runs(index), seed)
    slim = GameDraws(
        dict(game.positions), {}, dict(game.chances), dict(game.absent), None
    )
    return slim, dict(_score_game(game, rules, BLOCK))


class KeptWeek[T]:
    """`T` is everything a game's forecast is prepared from. Two that compare equal
    have to give the same forecast, and one handed over is not changed after."""

    def __init__(
        self,
        week: int,
        *,
        seed: int,
        prepare: Callable[[T], Forecast],
        workers: Workers | None = None,
    ) -> None:
        self.week = week
        self.seed = seed
        self._prepare = prepare
        self._workers = workers
        self._rules: Mapping[int, ScoringRule] = {}
        self._games: dict[str, _Game[T]] = {}
        self._blocks: dict[int, ScoredBatch] = {}
        """What is drawn of each block, by the block's place in the run order."""

        self._changed: dict[str, int] = {}
        """The update each game last changed in."""

        self._updates = 0

    def update(
        self,
        games: Mapping[str, T],
        *,
        sits: Mapping[int, float],
        rules: Mapping[int, ScoringRule],
    ) -> None:
        """Take the week as it now stands, dropping the draws of each game that
        changed or is gone. `sits` is each player's chance of missing his game."""
        if not games:
            # `ready` would take every block for finished.
            raise ValueError(f"no games to draw in week {self.week}")
        now = {}
        for key, inputs in games.items():
            old = self._games.get(key)
            forecast = (
                old.forecast
                if old is not None and old.inputs == inputs
                else self._prepare(inputs)
            )
            chances = {p: sits[p] for p in forecast.positions if sits.get(p)}
            now[key] = _Game(inputs, forecast, chances)
        # Without their stat lines, draws cannot be scored by other rules.
        good = {
            key
            for key, game in now.items()
            if game == self._games.get(key) and rules == self._rules
        }
        self._games, self._rules = now, rules
        self._updates += 1
        self._changed = {
            key: self._changed[key] if key in good else self._updates for key in now
        }
        for index in self._blocks:
            drawn = self._drawn(index)
            if drawn.keys() - good:
                self._keep(index, {key: drawn[key] for key in drawn.keys() & good})

    def _drawn(self, index: int) -> Mapping[str, GameDraws]:
        block = self._blocks.get(index)
        return {} if block is None else block.nfl.weeks[self.week]

    def _keep(
        self,
        index: int,
        games: Mapping[str, GameDraws],
        scored: Mapping[GameDraws, Mapping[int, Vector]] | None = None,
    ) -> None:
        self._blocks[index] = ScoredBatch(
            NFLBatch(_runs(index), self.seed, {self.week: games}),
            self._rules,
            scored=scored,
            previous=[self._blocks[index]] if index in self._blocks else [],
        ).without_stats()

    def _fill(self, missing: Iterator[tuple[int, str]], deadline: float) -> None:
        workers = self._workers
        for group in batched(missing, workers.size if workers else 1):
            if workers is None:
                index, key = group[0]
                game = self._games[key]
                draws = _draw(
                    self.week, game.forecast, game.sits, _runs(index), self.seed
                )
                self._keep(index, {**self._drawn(index), key: draws})
            else:
                pending = []
                for index, key in group:
                    game = self._games[key]
                    pending.append(
                        workers.executor.submit(
                            _simulate,
                            self._prepare,
                            game.inputs,
                            self.week,
                            self.seed,
                            index,
                            game.sits,
                            self._rules,
                        )
                    )
                for (index, key), future in zip(group, pending, strict=True):
                    draws, points = future.result()
                    # Unpickling can make read-only arrays writable again.
                    for values in (*points.values(), *draws.absent.values()):
                        values.flags.writeable = False
                    self._keep(
                        index,
                        {**self._drawn(index), key: draws},
                        {draws: MappingProxyType(points)},
                    )
            if time.monotonic() >= deadline:
                return

    def draw(self, start: int, runs: int, *, deadline: float) -> None:
        """Draw missing blocks in run order. Check the monotonic deadline
        after each group so even an expired slice makes progress."""
        self._fill(
            (
                (index, key)
                for index in range(start // BLOCK, -(-runs // BLOCK))
                for key in self._games
                if key not in self._drawn(index)
            ),
            deadline,
        )

    def extend(self, runs: int, *, deadline: float) -> None:
        """Give priority to games unchanged the longest, since their draws
        are the likeliest to be kept."""
        held = self.held()
        self._fill(
            (
                (index, key)
                for key in sorted(self._games, key=self._changed.__getitem__)
                for index in range(held[key] // BLOCK, -(-runs // BLOCK))
            ),
            deadline,
        )

    def held(self) -> dict[str, int]:
        """How many runs each game is drawn for, from the first on."""
        blocks = dict.fromkeys(self._games, 0)
        for key in blocks:
            while key in self._drawn(blocks[key]):
                blocks[key] += 1
        return {key: count * BLOCK for key, count in blocks.items()}

    def scores(self, key: str) -> list[Mapping[int, Vector]]:
        """Every player's points in one game, block by block."""
        blocks = (self._blocks[i] for i in range(self.held()[key] // BLOCK))
        return [block.points[block.nfl.weeks[self.week][key]] for block in blocks]

    def filled(self, index: int, held: Mapping[str, int]) -> dict[str, GameDraws]:
        """A block of every game, where one with fewer runs than that repeats its own.
        `held` is how many each has. Games are drawn apart from one another, so any
        run of one can stand beside any run of the rest."""
        return {
            key: self._drawn(index % (runs // BLOCK))[key] for key, runs in held.items()
        }

    def scored(self, index: int, held: Mapping[str, int]) -> ScoredBatch:
        """The block `filled` gives, with its points."""
        return ScoredBatch(
            NFLBatch(
                _runs(index),
                self.seed,
                {self.week: self.filled(index, held)},
            ),
            self._rules,
            previous=[
                self._blocks[index % n]
                for n in {runs // BLOCK for runs in held.values()}
            ],
        )

    def ready(self, start: int) -> Iterator[ScoredBatch]:
        """Each block from run `start` on, up to the first with a game missing."""
        if start % BLOCK:
            raise ValueError(f"run {start} is inside a block of {BLOCK}")
        index = start // BLOCK
        while self._drawn(index).keys() == self._games.keys():
            yield self._blocks[index]
            index += 1
