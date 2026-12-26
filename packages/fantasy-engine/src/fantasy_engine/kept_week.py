"""One week's NFL games, drawn a block of runs at a time and kept, so that a
change to one game redraws that game alone."""

import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from .game_season import ScoredBatch
from .nfl_draws import Forecast, GameDraws, NFLBatch, draw_nfl
from .play_by_play.simulation import BLOCK
from .scoring import ScoringRule


@dataclass(frozen=True)
class _Game[T]:
    inputs: T
    forecast: Forecast
    sits: Mapping[int, float]


class KeptWeek[T]:
    """`T` is everything a game's forecast is prepared from. Two that compare equal
    have to give the same forecast, and one handed over is not changed after."""

    def __init__(
        self, week: int, *, seed: int, prepare: Callable[[T], Forecast]
    ) -> None:
        self.week = week
        self.seed = seed
        self._prepare = prepare
        self._rules: Mapping[int, ScoringRule] = {}
        self._games: dict[str, _Game[T]] = {}
        self._blocks: dict[int, ScoredBatch] = {}
        """What is drawn of each block, by the block's place in the run order."""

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
        good = {key for key, game in now.items() if game == self._games.get(key)}
        self._games, self._rules = now, rules
        for index in self._blocks:
            drawn = self._drawn(index)
            self._keep(index, {key: drawn[key] for key in drawn.keys() & good})

    def _drawn(self, index: int) -> Mapping[str, GameDraws]:
        block = self._blocks.get(index)
        return {} if block is None else block.nfl.weeks[self.week]

    def _keep(self, index: int, games: Mapping[str, GameDraws]) -> None:
        runs = range(index * BLOCK, (index + 1) * BLOCK)
        self._blocks[index] = ScoredBatch(
            NFLBatch(runs, self.seed, {self.week: games}),
            self._rules,
            previous=self._blocks.get(index),
        )

    def draw(self, start: int, runs: int, *, deadline: float) -> None:
        """Draw what is missing from run `start` until `runs` are ready. Past
        `deadline`, a reading of `time.monotonic()`, it starts no game but the
        first, so every call makes progress."""
        first = True
        for index in range(start // BLOCK, -(-runs // BLOCK)):
            for key, game in self._games.items():
                if key in (drawn := self._drawn(index)):
                    continue
                if not first and time.monotonic() >= deadline:
                    return
                first = False
                batch = draw_nfl(
                    {self.week: [game.forecast]},
                    runs=BLOCK,
                    start=index * BLOCK,
                    seed=self.seed,
                    sits={self.week: game.sits},
                )
                (draws,) = batch.weeks[self.week].values()
                self._keep(index, {**drawn, key: draws})

    def held(self) -> dict[str, int]:
        """How many runs each game is drawn for, from the first on."""
        blocks = dict.fromkeys(self._games, 0)
        for key in blocks:
            while key in self._drawn(blocks[key]):
                blocks[key] += 1
        return {key: count * BLOCK for key, count in blocks.items()}

    def filled(self) -> Iterator[ScoredBatch]:
        """Each block up to the most runs any game is drawn for, where a game with
        fewer repeats its own. Games are drawn apart from one another, so any run of
        one can stand beside any run of the rest."""
        blocks = {key: runs // BLOCK for key, runs in self.held().items()}
        for index in range(max(blocks.values()) if all(blocks.values()) else 0):
            drawn = self._drawn(index)
            if drawn.keys() == blocks.keys():
                yield self._blocks[index]
                continue
            runs = range(index * BLOCK, (index + 1) * BLOCK)
            games = {key: self._drawn(index % n)[key] for key, n in blocks.items()}
            yield ScoredBatch(
                NFLBatch(runs, self.seed, {self.week: games}),
                self._rules,
                previous=self._blocks.get(index),
            )

    def ready(self, start: int) -> Iterator[ScoredBatch]:
        """Each block from run `start` on, up to the first with a game missing."""
        if start % BLOCK:
            raise ValueError(f"run {start} is inside a block of {BLOCK}")
        index = start // BLOCK
        while self._drawn(index).keys() == self._games.keys():
            yield self._blocks[index]
            index += 1
