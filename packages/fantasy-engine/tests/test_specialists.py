"""A reserve quarterback can take short-yardage carries without taking over at QB."""

from collections import Counter
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest
from fantasy_engine.nfl_model import Opportunity
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.allocate import choose, depth_chart, touches
from fantasy_engine.play_by_play.parameters import Array
from fantasy_engine.play_by_play.simulation import (
    BLOCK,
    DOWN,
    FUMBLE,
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


def runners(
    f: Forecast,
    *,
    down: int = 3,
    fumble: bool = False,
    relief: bool = False,
    out: bool = False,
    starter_out: bool = False,
) -> Array:
    roster = f.rosters[0]
    game = np.repeat(np.arange(BLOCK), 20)
    z = np.zeros((len(game), PASSER + 1), dtype=np.int16)
    z[:, KIND] = np.tile([RUSH, RUSH, RUSH, RUSH, SCRAMBLE], len(game) // 5)
    z[:, DOWN] = down
    z[:, FUMBLE] = fumble
    z[:, NEED] = np.tile([1, 1, 2, 8, 1], len(game) // 5)
    z[:, SPOT] = np.tile([1, 45, 45, 45, 45], len(game) // 5)
    if relief:
        z[:, PASSER] = RELIEF
    active = roster.available({})[game]
    active[:, 0] = not (relief or starter_out)
    active[:, roster.ids == 6] = not out
    who = touches(
        roster,
        f.fit,
        np.random.default_rng(87),
        game,
        z,
        active,
        depth_chart(active, roster.qbs),
        np.zeros((len(game), 4), bool),
        np.zeros((BLOCK, 4)),
    )(np.arange(len(game)), active)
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
    first = runners(short, down=1)
    with patch("fantasy_engine.play_by_play.allocate.choose", wraps=choose) as draw:
        second = runners(short, down=2)
        fourth = runners(short, down=4)
        runners(short, down=4, fumble=True)
    assert goal > other > 0.2
    assert fourth[0] > goal > first[0]
    assert fourth[0] > second[0] > first[0]
    assert fourth[1] > other > 3 * second[1]
    # At two and eight yards the starter's share moves the specialist's interval
    # within the draw, so compare its width directly.
    roster = short.rosters[0]
    specialist = roster.ids[roster.runners] == 6
    shares = []
    for call in draw.call_args_list:
        weight = call.args[0].reshape(-1, 5, len(specialist))[:, :4]
        shares.append(weight[:, :, specialist].sum(2) / weight.sum(2))
    np.testing.assert_allclose(shares[0][:, 2:], shares[1][:, 2:])
    np.testing.assert_allclose(shares[1], shares[2])
    np.testing.assert_array_equal(fourth[4:], second[4:])
    assert max(two, long) < 0.02 and scramble == 0
    assert goal > runners(forecast((1,) * 8, td=0.02))[0]
    assert other > runners(forecast(()))[1] > runners(forecast((8,) * 8))[1]
    assert not runners(short, out=True).any()
    assert not runners(forecast((1,) * 8, 0, 0)).any()
    assert not short.rosters[0].replaced
    if position == QB:
        relief = runners(short, relief=True)
        assert np.all((0.02 < relief[:4]) & (relief[:4] < 0.12))
        assert relief[4] == 1
        assert runners(short, starter_out=True)[4] == 1
    else:
        assert runners(short, relief=True)[1] > 0.2
        fill_in = runners(short, starter_out=True)
        assert fill_in[1] > 0.2 and fill_in[4] == 0
