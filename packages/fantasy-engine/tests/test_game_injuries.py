"""Backs, receivers, and tight ends hurt during a simulated game."""

import sys
from collections import Counter
from dataclasses import replace
from typing import Any

import numpy as np
import pytest
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.nfl_model import Outcome, Snapshot, State, totals
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.injuries import injure
from fantasy_engine.play_by_play.parameters import Array, parameters
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.projection_model import RB, TE, WR
from test_nfl_model import matchup

FIT = {"hurt_clock": np.ones(4)}


def club(state: State | None = None) -> Snapshot:
    """The home side with a second back and two more receivers."""
    snap = matchup(state)
    home = {
        **snap.sides[0],
        6: Counter({23: 7, 24: 28, 58: 1, 53: 1, 42: 8}),
        7: Counter({58: 6, 53: 4, 42: 50}),
        8: Counter({58: 3, 53: 2, 42: 20}),
    }
    return replace(
        snap,
        sides=(home, snap.sides[1]),
        positions={**snap.positions, 6: RB, 7: WR, 8: WR},
    )


def stays(wait: int, touches: list[int], downs: int = 12) -> list[int]:
    """The downs one player is on the field for when each listed touch hurts him."""

    field = np.ones((downs, 2), bool)

    def carrier(plays: Array, active: Array) -> Array:
        field[:] = active
        who = np.full(downs, -1)
        who[touches] = np.where(active[touches, 0], 0, 1)
        return who[plays]

    injure(
        np.array([[1.0, 0.0], [0.0, 0.0]]),
        {**FIT, "delays": np.eye(3)[wait]},
        np.random.default_rng(1),
        np.zeros(downs, int),
        np.zeros(downs, int),
        np.ones(downs, bool),
        field.copy(),
        carrier,
    )
    assert field[:, 1].all()
    return [int(i) for i in np.flatnonzero(field[:, 0])]


def test_a_hurt_player_misses_the_snaps_his_injury_costs() -> None:
    assert stays(0, [3]) == [0, 1, 2, 3, *range(5, 12)]
    assert stays(1, [3]) == [0, 1, 2, 3, 9, 10, 11]
    assert stays(2, [3]) == [0, 1, 2, 3]


def test_he_can_be_hurt_again_only_once_he_is_back() -> None:
    # The touch on down 5 would have come while he was out.
    assert stays(1, [3, 5]) == stays(1, [3])
    assert stays(1, [1, 8]) == [0, 1, 7, 8]


def test_a_backup_can_be_hurt_on_the_work_he_takes_over() -> None:
    # Either back is hurt as soon as he gets the ball, and the second only gets it
    # once the first is gone. Nobody is left for the last two plays of a game.
    game = np.repeat([0, 1], 4)

    def carrier(plays: Array, active: Array) -> Array:
        who = np.where(active[:, 0], 0, np.where(active[:, 1], 1, 2))
        return np.asarray(who[plays])

    who, left, _ = injure(
        np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 0.0]]),
        {**FIT, "delays": np.eye(3)[2]},
        np.random.default_rng(1),
        game,
        np.zeros(8, int),
        np.ones(8, bool),
        np.ones((8, 3), bool),
        carrier,
    )
    assert who.tolist() == [0, 1, 2, 2] * 2
    assert left[:2].tolist() == [[True, True, False]] * 2
    assert not left[2:].any()


def test_who_gets_some_of_the_plays_matches_who_gets_them_all(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checked = 0

    def compare(*args: Any) -> tuple[Array, Array, Array]:
        nonlocal checked
        active, carrier = args[-2:]
        rng = np.random.default_rng(3)
        some = np.sort(rng.choice(len(active), 500, replace=False))
        # With several players missing from each play, much of the work moves.
        for field in (active, active & (rng.random(active.shape) < 0.6)):
            whole = carrier(np.arange(len(active)), field)
            np.testing.assert_array_equal(carrier(some, field), whole[some])
            checked += 1
        return injure(*args)

    module = sys.modules["fantasy_engine.play_by_play.allocate"]
    monkeypatch.setattr(module, "injure", compare)
    drawn(Forecast(club(), season=2026, week=10), 1)
    assert checked == 4


def drawn(forecast: Forecast, blocks: int = 8) -> list[Outcome]:
    return list(forecast.outcomes(range(blocks * BLOCK), 5))


@pytest.mark.parametrize("state", [None, State(2100, -3, 65, 1, 10, 2, 2)])
def test_teammates_take_the_work_and_the_football_stays(state: State | None) -> None:
    f = Forecast(club(state), season=2026, week=10)
    hurt = drawn(f)
    for roster in f.rosters:
        roster.risk[:] = 0
    healthy = drawn(f)
    assert not any(run.hurt for run in healthy)
    several = unlisted = 0
    for before, after in zip(healthy, hurt, strict=True):
        assert before.drives == after.drives
        for one, two in zip(before.lines, after.lines, strict=True):
            assert totals(one) == totals(two)
        assert before.lines[0].get(1) == after.lines[0].get(1)
        home = after.hurt & {2, 3, 4, 6, 7, 8}
        several += len(home) > 1
        if home == {4}:
            gone = before.lines[0].get(4, Counter())[23]
            kept = after.lines[0].get(4, Counter())[23]
            assert kept <= gone
            unlisted += (
                after.lines[0].get(0, Counter())[23]
                > (before.lines[0].get(0, Counter())[23])
            )
    assert several and unlisted
    rate = np.mean([4 in run.hurt for run in hurt])
    assert 0.02 < rate < 0.1


def test_injuries_widen_the_spread_and_leave_the_averages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = Forecast(club(), season=2026, week=10)
    monkeypatch.setitem(parameters(2026)[0], "hurt", np.zeros((3, 2)))
    plain = Forecast(club(), season=2026, week=10)
    runs = range(32 * BLOCK)
    one, _ = plain.draw_batch(runs, 9, {})
    two, _ = f.draw_batch(runs, 9, {})
    for pid, stat in ((4, 23), (6, 23), (2, 58), (7, 58)):
        assert two[pid][stat].mean() == pytest.approx(one[pid][stat].mean(), rel=0.02)
    low = [(stats[4][23] <= 5).mean() for stats in (one, two)]
    assert low[1] > low[0] + 0.005


def test_recorded_work_stays_and_a_ruled_out_player_is_not_hurt_again() -> None:
    snap = replace(
        club(State(2100, -3, 65, 1, 10, 2, 2)),
        recorded=({2: Counter({58: 3, 53: 2}), 4: Counter({23: 9, 24: 40})}, {}),
        injuries={2: None, 4: 1},
    )
    f = Forecast(snap, season=2026, week=10)
    runs = drawn(f, 4)
    assert not any(2 in run.hurt or 2 in run.lines[0] for run in runs)
    # A back with an unsettled injury can come back and be hurt again.
    assert any(4 in run.hurt and run.lines[0].get(4) for run in runs)
    game = draw_nfl({10: [f]}, runs=4 * BLOCK, seed=5).weeks[10]["game"]
    np.testing.assert_array_equal(game.stats[2][58], 3)
    assert game.stats[4][23].min() == 9


def test_the_passer_is_left_to_the_offense() -> None:
    snap = matchup()
    f = Forecast(
        replace(snap, positions={**snap.positions, 1: TE}), season=2026, week=10
    )
    assert not f.rosters[0].risk[0].any()
