"""A forecast with the shape of the real one and none of its football: each
team's remaining points are one normal draw around what it is projected."""

import time
from collections.abc import Mapping
from random import Random
from typing import Any


class StandIn:
    def __init__(self, *, seconds_per_run: float = 0.0, most: int = 250) -> None:
        self.kept: dict[tuple[str, int, int], float] = {}
        self.seconds_per_run = seconds_per_run
        self.most = most
        self.drawn = 0

    def version(self) -> str:
        return "stand-in"

    def _draw(self, team: str, seed: int, run: int) -> float:
        key = (team, seed, run)
        if key not in self.kept:
            self.drawn += 1
            self.kept[key] = Random(f"{team} {seed} {run}").gauss()
        return self.kept[key]

    def advance(
        self,
        state: Mapping[str, Any],
        *,
        seed: int,
        done: int,
        saved: Any,
        runs: int,
        deadline: float,
    ) -> tuple[int, Any, Any]:
        wins = saved or 0
        first, second = sorted(state["teams"])
        start = done
        for run in range(start, min(runs, start + self.most)):
            if run > start and time.monotonic() >= deadline:
                break
            totals = [
                points + left + left**0.5 * self._draw(team, seed, run)
                for team in (first, second)
                for points, left in [state["teams"][team]]
            ]
            wins += totals[0] > totals[1]
            done = run + 1
            time.sleep(self.seconds_per_run)
        # Naming the state shows an answer filed under another one.
        return done, wins, {"play": state["play"], "chance": wins / done}
