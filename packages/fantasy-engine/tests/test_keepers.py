"""Starting quarterback carries on designed runs and broken plays."""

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
    FUMBLE,
    GAIN,
    KIND,
    LOST,
    NEED,
    PASSER,
    RELIEF,
    RUSH,
    SCRAMBLE,
    SPOT,
    TD,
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
        1: {**snap.sides[0][1], 23: carries, 24: 4 * carries, 25: 0.2},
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


def sample(
    runs: ShortRuns,
    need: int,
    carries: int = 4,
    *,
    gain: int = 0,
    fumble: bool = False,
    lost: bool = False,
) -> np.ndarray:
    f = forecast(runs, carries)
    roster = f.rosters[0]
    game = np.repeat(np.arange(BLOCK), 64)
    z = np.zeros((len(game), PASSER + 1), dtype=np.int16)
    z[:, DOWN] = np.tile([3, 4, 1, 2, 2, 4, 4, 4], len(game) // 8)
    z[:, SPOT] = np.tile([45, 45, need, need, 45, 45, 45, 45], len(game) // 8)
    z[:, NEED] = need
    z[:, GAIN] = np.minimum(gain, z[:, SPOT])
    z[:, TD] = z[:, GAIN] == z[:, SPOT]
    z[:, FUMBLE] = fumble
    z[:, LOST] = lost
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
    )(np.arange(len(game)), active)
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


def test_sneaks_concentrate_on_short_gains_even_for_the_same_team() -> None:
    kept = {gain: sample((), 1, gain=gain) == 1 for gain in (-1, 0, 1, 2, 8)}
    midfield = {gain: runs[:, :2].mean() for gain, runs in kept.items()}
    assert midfield[-1] < midfield[0] < midfield[1]
    assert midfield[8] < midfield[0] < midfield[2]
    assert 0.07 < kept[1][:, 2:4].mean() < 0.18


def test_a_fumble_for_no_gain_often_belongs_to_a_pocket_passer() -> None:
    clean = sample((), 10, 2)
    recovered = sample((), 10, 2, fumble=True)
    lost = sample((), 10, 2, fumble=True, lost=True)
    gained = sample((), 10, 2, gain=5, fumble=True)
    assert (gained[:, 4] == 1).mean() < 0.05
    assert 0.5 < (lost[:, 4] == 1).mean() < (recovered[:, 4] == 1).mean()
    np.testing.assert_array_equal(clean[:, 5:], recovered[:, 5:])
    np.testing.assert_array_equal(clean[:, 5:], lost[:, 5:])


def test_fumbles_cluster_on_runs_for_no_gain_but_fewer_are_lost() -> None:
    f = forecast(())
    _, z, _ = f.matchup.raw(1536, f.state, 9, 0)
    runs = z[(z[:, KIND] == RUSH) & (z[:, TD] == 0)]
    gain, short = runs[:, GAIN], runs[:, NEED] == 1
    stop = gain == 0
    assert (
        runs[stop & ~short, FUMBLE].mean()
        > runs[stop & short, FUMBLE].mean()
        > runs[gain < 0, FUMBLE].mean()
        > runs[gain > 0, FUMBLE].mean()
    )
    loose = runs[:, FUMBLE] == 1
    assert runs[loose & stop, LOST].mean() < runs[loose & ~stop, LOST].mean()
