"""Numerical checks for the offline four-week sampling experiment."""

import importlib
import sys
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from fantasy_engine.game_season import Scores, _play
from fantasy_engine.season_odds import (
    POINTS_FOR,
    Fixture,
    Season,
    TeamScore,
    _Simulation,
)


@pytest.fixture
def study(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.syspath_prepend(Path(__file__).parents[1] / "experiments")
    with patch.dict(sys.modules):
        return SimpleNamespace(
            season=importlib.import_module("reuse"),
            live=importlib.import_module("reuse_live"),
        )


def test_crossing_playoff_weeks_matches_exhaustive_league_results(
    study: SimpleNamespace,
) -> None:
    # A narrow score range makes ties frequent. Three draws per round
    # keep exhaustive enumeration cheap.
    rng = np.random.default_rng(100)
    playoff = rng.integers(0, 3, (3, 12, 3))
    regular = rng.integers(0, 4, (12, 27))
    teams = list(range(12))
    season = Season(
        dict.fromkeys(teams, 0),
        [],
        [Fixture(14, t, t + 1) for t in teams[::2]],
        [15, 16, 17],
        {(w, t): TeamScore(0, 0) for w in range(14, 18) for t in teams},
        6,
        POINTS_FOR,
        False,
    )
    simulation = _Simulation(season, seed=17)
    trials = np.array(list(product(range(3), repeat=3)))
    coins = np.array([simulation.draws(i)[1] for i in range(27)])
    field = study.season.seed(regular, np.arange(12), regular, coins)
    actual = study.season.integrated(playoff, field, np.arange(12))
    paths = np.array([playoff[w][:, trials[:, w]] for w in range(3)])
    points = {(14, t): regular[t].astype(float) for t in teams}
    points.update(
        {(15 + w, t): paths[w, t].astype(float) for w in range(3) for t in teams}
    )
    scores = Scores(season, range(27), 17, points)
    for row, reference in enumerate(_play(scores, simulation)):
        # Compare the average over all 27 paths and the engine's single path.
        fields = field[:, row : row + 1, :].repeat(27, axis=1)
        outcomes = study.season.champions(paths, fields)
        counts = np.bincount(outcomes[0], minlength=12)
        np.testing.assert_allclose(actual[:, row], counts / 27, atol=1e-14)
        assert reference.seeds[:6] == field[0, row].tolist()
        assert reference.champion == outcomes[0, row]


def test_reshuffle_keeps_every_game_and_source_block_together(
    study: SimpleNamespace,
) -> None:
    n = study.season.BLOCK
    values = np.broadcast_to(np.arange(2 * n), (4, 2 * n))
    out = study.season.permute(
        values, [np.array([0, 2]), np.array([1, 3])], np.random.default_rng(17)
    )
    np.testing.assert_array_equal(out[:2], out[2:])
    assert np.any(out[0] != out[1])
    np.testing.assert_array_equal(
        np.sort(out.reshape(4, 2, n), axis=-1), values.reshape(4, 2, n)
    )


def test_all_pairs_includes_ties_and_negative_margins(study: SimpleNamespace) -> None:
    a, b = np.array([-3, 0, 0, 1]), np.array([-4, 0, 1])
    assert study.live.all_pairs(a, b) == pytest.approx(
        np.mean((1 + np.sign(a[:, None] - b)) / 2)
    )
