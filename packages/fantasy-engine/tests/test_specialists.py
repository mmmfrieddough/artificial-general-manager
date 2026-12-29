"""A direct snap is a designed carry even when a quarterback takes it."""

from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
from fantasy_engine.nfl_model import Opportunity
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.allocate import touches
from fantasy_engine.play_by_play.parameters import Array
from fantasy_engine.play_by_play.simulation import (
    BLOCK,
    DOWN,
    KIND,
    NEED,
    PASSER,
    RELIEF,
    RUSH,
    SCRAMBLE,
    SPOT,
)
from fantasy_engine.projection_model import QB, TE
from test_nfl_model import matchup


def runners(f: Forecast, *, relief: bool = False, out: bool = False) -> Array:
    roster = f.rosters[0]
    game = np.repeat(np.arange(BLOCK), 20)
    z = np.zeros((len(game), PASSER + 1), dtype=np.int16)
    z[:, KIND] = np.tile([RUSH, RUSH, RUSH, RUSH, SCRAMBLE], len(game) // 5)
    z[:, DOWN] = 3
    z[:, NEED] = np.tile([1, 1, 2, 8, 1], len(game) // 5)
    z[:, SPOT] = np.tile([1, 45, 45, 45, 45], len(game) // 5)
    if relief:
        z[:, PASSER] = RELIEF
    active = roster.available({})[game]
    active[:, 0] = not relief
    active[:, roster.ids == 6] = not out
    who = touches(
        roster,
        f.fit,
        np.random.default_rng(87),
        game,
        z,
        active,
        np.zeros((len(game), 4), bool),
        np.zeros((BLOCK, 4)),
    )
    return np.asarray((roster.ids[who] == 6).reshape(-1, 5).mean(0))


@pytest.mark.parametrize("position", [TE, QB])
def test_a_specialist_keeps_his_work_on_short_designed_runs(position: int) -> None:
    snap = matchup()

    def forecast(
        prior: tuple[int, ...], td: float = 0.16, carries: float = 1
    ) -> Forecast:
        home = {**snap.sides[0], 6: Counter({23: carries, 24: 3 * carries, 25: td})}
        return Forecast(
            replace(
                snap,
                positions={**snap.positions, 6: position},
                sides=(home, snap.sides[1]),
                prior_carries={6: prior},
                opportunities=((Opportunity(1, runner=6, distance=1),), ()),
            ),
            season=2026,
            week=12,
        )

    short = forecast((1,) * 8)
    goal, other, two, long, scramble = runners(short)
    assert goal > other > 0.2
    assert max(two, long) < 0.02 and scramble == 0
    assert goal > runners(forecast((1,) * 8, td=0.02))[0]
    assert other > runners(forecast(()))[1] > runners(forecast((8,) * 8))[1]
    assert not runners(short, out=True).any()
    assert not runners(forecast((1,) * 8, 0, 0)).any()
    assert not short.rosters[0].replaced
    if position == QB:
        assert not runners(short, relief=True).any()
    else:
        assert runners(short, relief=True)[1] > 0.2
