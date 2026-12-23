import importlib
import math
import statistics
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest


@pytest.fixture
def study(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    return importlib.import_module("same_game")


def test_weekly_pairs_use_the_club_of_the_appearance(study: ModuleType) -> None:
    season = SimpleNamespace(
        year=2022,
        last_week=17,
        kickoffs={17: (1, 2)},
        fetched=3,
        game={
            (1, 17): (3, 1, 2),
            (3, 17): (1, -1, 2),
            (2, 17): (4, 1, 2),
            (4, 17): (2, -1, 2),
        },
        pos={11: 1, 12: 3, 13: 3, 14: 2, 15: 1, -16003: 16}.get,
        rows=[
            [11, 17, 1, 16, 0, {"3": 250}],
            [11, 17, 0, 20, 1, {"3": 300}],
            [11, 17, 0, 0, 3, {}],
            [12, 17, 1, 9, 0, {"53": 4}],
            [12, 17, 0, 0, 1, {"210": 1}],
            [13, 17, 1, 12, 0, {"53": 5}],
            [13, 17, 0, 0, 1, {"155": 1}],
            [14, 17, 1, 0, 0, {"210": 1}],
            [15, 17, 1, 14, 0, {"3": 200}],
            [15, 17, 0, 15, 2, {"3": 225}],
            [-16003, 17, 1, 9, 0, {"99": 3}],
            [-16003, 17, 0, 5, 3, {"99": 2}],
        ],
    )
    [(lines, results, opponents)] = study.weekly(season)
    assert {p.pid for p in lines} == {11, 12, 13, -16003}
    assert opponents == {1: 3, 3: 1}
    pairs = {k: (a, b) for k, a, b in study.pairs(lines, results, opponents)}
    assert set(pairs) == {
        ("same", "QB", "WR"),
        ("opp", "QB", "DST"),
        ("opp", "WR", "DST"),
    }
    qb, wr = pairs["same", "QB", "WR"]
    assert qb["yards"] == 0.5 and sum(qb.values()) == 1
    assert sum(wr.values()) == -3


def test_opposing_defense_and_all_passers(study: ModuleType) -> None:
    players = [
        study.Line(1, 1, 1, 0, {1: 2, 3: 42, 4: 1, 20: 1, 64: 2}),
        study.Line(2, 1, 3, 0, {1: 1, 3: 8, 42: 50, 53: 3, 43: -0.25, 95: 8, 99: 4}),
    ]
    defense = [study.Line(-16003, 3, 16, 0, {95: 1, 99: 3})]
    assert dict(study.differences(players, defense)) == {
        "yards": 0,
        "catches": 0,
        "td": 1.25,
        "picks": 0,
        "sacks": 1,
    }


def test_volume_includes_other_positions(study: ModuleType) -> None:
    def player(pid: int, targets: int) -> object:
        return study.Line(pid, 1, 2 if pid == 3 else 3, 0, {58: targets})

    projected = [player(1, 5), player(2, 3), player(3, 2)]
    actual = {1: player(1, 6), 2: player(2, 9), 3: player(3, 5)}
    assert list(study.shares(projected, actual, 3, 58)) == [
        {"volume": 5, "share": -4},
        {"volume": 3, "share": 3},
    ]


def test_uncertainty_drops_whole_weeks(study: ModuleType) -> None:
    blocks = [[(1, 2), (2, 5)], [(3, 0)], [(2, 4), (3, 7)]]
    n, r, se, parts = study.estimate(
        [[({"a": x, "b": 1}, {"c": y}) for x, y in block] for block in blocks]
    )
    assert n == 5
    assert r == pytest.approx(statistics.correlation([1, 2, 3, 2, 3], [2, 5, 0, 4, 7]))
    assert parts["a", "c"] == pytest.approx(r) and parts["b", "c"] == 0
    omitted = [
        statistics.correlation([3, 2, 3], [0, 4, 7]),
        statistics.correlation([1, 2, 2, 3], [2, 5, 4, 7]),
        statistics.correlation([1, 2, 3], [2, 5, 0]),
    ]
    assert se == pytest.approx(math.sqrt(2) * statistics.pstdev(omitted))
