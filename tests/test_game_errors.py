"""Numerical checks on the historical game analysis."""

import gzip
import importlib
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture
def games(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        return importlib.import_module("games")


def test_drive_count_uses_first_possession_once_per_game(
    games: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "plays.csv.gz"
    with gzip.open(path, "wt") as file:
        file.write(
            "season_type,week,game_id,fixed_drive,posteam\n"
            "REG,1,A,1,\n"
            "REG,1,A,1,LA\n"
            "REG,1,A,1,WAS\n"
            "REG,1,A,2,WAS\n"
            "REG,1,B,1,LV\n"
            "POST,1,C,1,LA\n"
        )
    season = SimpleNamespace(abbrev={14: "LAR", 28: "Wsh", 13: "Oak"})
    assert games.drives(path, season) == {(14, 1): 1, (28, 1): 1, (13, 1): 1}


def test_pairs_keep_both_receivers_and_only_the_opposing_defense(
    games: ModuleType,
) -> None:
    club = {1: 2, 2: 1, 3: 4}
    players = [
        games.Player(pid, pos, team, 10, 0, Counter(), Counter())
        for pid, pos, team in [
            (1, 1, 1),
            (2, 3, 1),
            (3, 3, 1),
            (-16002, 16, 2),
            (-16003, 16, 3),
        ]
    ]
    samples = Counter(key for key, _ in games.pairs(players, club))
    assert samples == {
        (1, 3, True): 2,
        (1, 16, False): 1,
        (3, 3, True): 1,
        (3, 16, False): 2,
    }


def test_correlation_parts_include_misses_and_scale_each_player(
    games: ModuleType,
) -> None:
    sample = []
    for i, (projection, score) in enumerate([(4, 0), (9, 3), (16, 12)]):
        qb = games.Player(1, 1, 1, 9, 3 * i, Counter(), Counter())
        wr = games.Player(
            2, 3, 1, projection, score - projection, Counter({43: 1}), Counter({43: i})
        )
        sample.append((qb, wr))
    parts = games.contributions(sample)
    y = [-4 / 5**0.5, -2, -1]
    assert sum(parts.values()) == pytest.approx(games.estimate(list(enumerate(y))))
    assert parts["TD"] > 0
    assert parts["other"] < 0


def test_allocation_uses_actual_volume_including_unprojected_carries(
    games: ModuleType,
) -> None:
    projected = {1: Counter({23: 3}), 2: Counter({23: 1})}
    actual = {1: Counter({23: 5}), 3: Counter({23: 3})}
    # At eight carries the projected split is six and two, with none for the third.
    summary = games.shares(projected, actual, 23)
    assert summary["count"] == 8
    assert summary["unlisted"] == 3
    assert summary["squared"] == 1 + 4 + 9
    assert summary["binomial"] == 3
