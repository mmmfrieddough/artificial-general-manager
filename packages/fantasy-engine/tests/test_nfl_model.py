"""The NFL game model as a release ships it, with nothing but the package."""

import json
import lzma
from collections import Counter

import pytest
from fantasy_engine import nfl_model
from fantasy_engine.nfl_model import Model, Snapshot, State, load
from fantasy_engine.projection_model import DST, QB, RB, TE, WR, K


@pytest.fixture(scope="module")
def model() -> Model:
    return load()


def matchup(state: State | None = None) -> Snapshot:
    home = {
        1: Counter({0: 34, 1: 22, 3: 240, 4: 2, 23: 4, 24: 15}),
        2: Counter({58: 16, 53: 10, 42: 120, 43: 1}),
        3: Counter({58: 10, 53: 7, 42: 80, 43: 1}),
        4: Counter({58: 8, 53: 5, 42: 40, 23: 22, 24: 95, 25: 1}),
        5: Counter({84: 2, 83: 2, 87: 3, 86: 3}),
        -16001: Counter({99: 2}),
    }
    away = {p + 10 if p > 0 else p - 1: line.copy() for p, line in home.items()}
    positions = {1: QB, 2: WR, 3: TE, 4: RB, 5: K, -16001: DST}
    positions |= {p + 10 if p > 0 else p - 1: pos for p, pos in positions.items()}
    return Snapshot(
        "game",
        (home, away),
        positions,
        state,
        None if state is None else 1,
        (0, 0) if state is None else (10, 7),
        ({}, {}),
    )


def mean_attempts(model: Model, snapshot: Snapshot) -> float:
    draws = list(model.predict(snapshot, 200, 1))
    return sum(line[0] for d in draws for t in d.lines for line in t.values()) / 200


def test_the_shipped_model_draws_whole_and_partial_games(model: Model) -> None:
    whole = mean_attempts(model, matchup())
    half = mean_attempts(model, matchup(State(1795, -3, 70, 1, 10, 3, 3)))
    assert 55 < whole < 80
    assert 0.35 * whole < half < 0.65 * whole


def test_a_ruled_out_receiver_leaves_the_football_as_it_was(model: Model) -> None:
    forecast = model.prepare(matchup())
    without = forecast.without({2})
    for run in range(20):
        played, sat = forecast.draw(run, 3), without.draw(run, 3)
        assert 2 not in sat.lines[0]
        assert played.drives == sat.drives
        assert played.lines[1] == sat.lines[1]
        assert played.lines[0][1][3] == sat.lines[0][1][3]


def test_data_of_another_format_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    packed = lzma.compress(json.dumps({"format": nfl_model.FORMAT + 1}).encode())
    monkeypatch.setattr(nfl_model, "fitted", lambda: packed)
    with pytest.raises(ValueError, match="format"):
        load()
