"""Starting quarterback carries in short yardage."""

from collections import Counter
from dataclasses import replace

import numpy as np
from fantasy_engine.nfl_model import ShortRuns
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.allocate import depth_chart, touches
from fantasy_engine.play_by_play.passer import short_runs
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
from fantasy_engine.projection_model import QB
from test_nfl_model import matchup


def test_a_partial_game_or_a_change_of_passer_leaves_no_evidence() -> None:
    assert not short_runs(Counter(), [1])
    assert not short_runs(Counter({1: 14}), [1])
    assert not short_runs(Counter({1: 21, 6: 2}), [1, 4])
    assert short_runs(Counter({1: 15, 6: 1}), [1, 6, 4]) == (
        (1, True),
        (1, False),
        (1, False),
    )


def forecast(runs: ShortRuns, carries: int = 4) -> Forecast:
    snap = matchup()
    home = {
        **snap.sides[0],
        1: {**snap.sides[0][1], 23: carries, 24: 4 * carries},
        6: Counter({23: 0.5, 24: 1, 25: 0.05}),
    }
    return Forecast(
        replace(
            snap,
            positions={**snap.positions, 6: QB},
            sides=(home, snap.sides[1]),
            short_runs=(runs, ()),
        ),
        season=2026,
        week=10,
    )


def test_the_same_starters_runs_have_more_weight() -> None:
    def odds(passer: int, kept: bool) -> float:
        f = forecast(((passer, kept),) * 5)
        assert f.rosters[1].keeper == 1
        return f.rosters[0].keeper

    assert odds(1, True) > odds(6, True) > forecast(()).rosters[0].keeper == 1
    assert odds(1, False) < odds(6, False) < 1


def sample(runs: ShortRuns, need: int, carries: int = 4) -> np.ndarray:
    f = forecast(runs, carries)
    roster = f.rosters[0]
    game = np.repeat(np.arange(BLOCK), 64)
    z = np.zeros((len(game), PASSER + 1), dtype=np.int16)
    z[:, DOWN] = np.tile([3, 4, 1, 2, 2, 4, 4, 4], len(game) // 8)
    z[:, SPOT] = np.tile([45, 45, need, need, 45, 45, 45, 45], len(game) // 8)
    z[:, NEED] = need
    z[:, KIND] = RUSH
    z[5::8, KIND] = SCRAMBLE
    z[6::8, PASSER] = RELIEF
    active = roster.available({})[game]
    active[6::8, 0] = False
    active[7::8, 0] = False
    who = touches(
        roster,
        f.fit,
        np.random.default_rng(187),
        game,
        z,
        active,
        depth_chart(active, roster.qbs),
        np.zeros((len(game), 4), bool),
        np.zeros((BLOCK, 4)),
    )
    return np.asarray(roster.ids[who].reshape(-1, 8))


def test_team_history_only_changes_the_starters_designed_one_yard_runs() -> None:
    before = sample((), 1)
    history = ((1, True),) * 10
    after = sample(history, 1)
    np.testing.assert_array_equal(sample(history, 2), sample((), 2))
    assert np.all((after[:, :4] == 1).mean(0) > (before[:, :4] == 1).mean(0))
    np.testing.assert_array_equal(before[:, 4:], after[:, 4:])
    assert abs((after[:, :4] == 6).mean() - (before[:, :4] == 6).mean()) < 0.02


def test_two_and_three_yards_to_go_depend_on_down_and_goal_line() -> None:
    baseline = sample((), 4)
    usual = (baseline == 1).mean(0)
    assert np.all(baseline[:, 5] == 1)
    for need in (2, 3):
        runners = sample((), need)
        third, fourth, first_goal, second_goal, second = (runners[:, :5] == 1).mean(0)
        assert third > usual[0] and fourth > usual[1]
        assert usual[2] < first_goal < usual[0]
        assert second < second_goal < usual[1]
        np.testing.assert_array_equal(runners[:, 5:], baseline[:, 5:])
        assert abs((runners[:, :5] == 6).mean() - (baseline[:, :5] == 6).mean()) < 0.02


def test_mobile_starters_keep_more_of_their_share_on_early_downs() -> None:
    def early_share(carries: int) -> float:
        kept = sample((), 10, carries) == 1
        return float(kept[:, 2:5].mean() / kept[:, :2].mean())

    assert early_share(2) < early_share(8) < 1
