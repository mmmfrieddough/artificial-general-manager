"""Checks for the offline cache and selective season replay."""

import importlib
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from fantasy_engine import Position, Starter
from fantasy_engine.game_season import GameSeason, ScoredBatch, Week
from fantasy_engine.nfl_draws import GameDraws, NFLBatch
from fantasy_engine.scoring import ScoringRule
from fantasy_engine.season_odds import POINTS_FOR, Fixture, Season, TeamScore
from fantasy_engine.uncertain_week import Candidate


@pytest.fixture
def experiment(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.syspath_prepend(Path(__file__).parents[1] / "experiments")
    with patch.dict(sys.modules):
        return SimpleNamespace(
            replay=importlib.import_module("replay_cost"),
            cache=importlib.import_module("replay_bank"),
            refresh=importlib.import_module("refresh_load"),
        )


def test_stored_game_keeps_absences_zero_lines_and_order(
    experiment: SimpleNamespace, tmp_path: Path
) -> None:
    game = GameDraws(
        {1: 1, -2: 16},
        {1: {3: np.array([15, -2, 0], dtype=np.int16)}, -2: {}},
        {1: 0.25},
        {1: np.array([False, False, True])},
        np.array([[2, 1], [3, 1], [1, 0]], dtype=np.int16),
    )
    path = tmp_path / "game.npz"
    experiment.cache.save(path, game)
    loaded = experiment.cache.load(path)
    assert loaded.positions == game.positions
    assert loaded.chances == game.chances
    assert loaded.stats[-2] == {}
    for actual, expected in zip(loaded.arrays(), game.arrays(), strict=True):
        np.testing.assert_array_equal(actual, expected, strict=True)


def test_selective_replay_preserves_coin_flips_on_nonconsecutive_runs(
    experiment: SimpleNamespace,
) -> None:
    # Playoff ties award the title to the higher seed. A change that ties
    # the regular game therefore exercises the original run's seeding coin.
    season = Season(
        {1: 0, 2: 0},
        [],
        [Fixture(1, 1, 2)],
        [2],
        {(w, t): TeamScore(1, 0) for w in (1, 2) for t in (1, 2)},
        2,
        POINTS_FOR,
        False,
    )
    game = GameDraws(
        {1: 3, 2: 3},
        {
            1: {53: np.ones(40, dtype=np.int16)},
            2: {53: np.arange(40, dtype=np.int16) % 2},
        },
        {},
        {},
        None,
    )
    nfl = NFLBatch(range(101, 141), 19, {w: {"game": game} for w in (1, 2)})
    first = Candidate(1, frozenset({4}), Starter(Position.WR, 1), 0)
    other = replace(first, player_id=2)
    final = Week(2, 2, {1: [first], 2: [first]})
    baseline = GameSeason(
        season, [Week(1, 1, {1: [], 2: [first]}), final], {4: 1}, {53: ScoringRule(1)}
    )
    plan = replace(baseline, weeks=[Week(1, 1, {1: [other], 2: [first]}), final])
    batch = ScoredBatch(nfl, plan.rules)
    original = batch.replay(baseline)
    full = batch.replay(plan)
    direct = experiment.replay.outcomes(full)
    fast, count = experiment.replay.changed(
        batch, plan, baseline, original, experiment.replay.outcomes(original)
    )
    assert count == 20
    assert set(direct[1::2]) == {1, 2}
    np.testing.assert_array_equal(fast, direct)


def test_refresh_replaces_only_the_game_that_changed(
    experiment: SimpleNamespace,
) -> None:
    stale = experiment.refresh.stale_seconds
    # By second 4 both games have 10k draws, but only game 1 has two
    # extra seconds of work to lose on a refresh.
    assert stale([(0, {1, 2}), (4, {1})], 10, 40) == (3, 23)
    assert stale([(0, {1, 2}), (4, {2})], 10, 40) == (3, 21)
    assert stale([(0, {1, 2})], 10, 1) == (1, 1)
