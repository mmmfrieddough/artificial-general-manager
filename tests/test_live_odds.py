"""The replayed weeks behind the live win chance comparison."""

import importlib
import sys
from collections import Counter
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import numpy as np
import pytest
from fantasy_engine.nfl_model import Opportunity, State


@pytest.fixture
def suite(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        return SimpleNamespace(
            cases=importlib.import_module("live_cases"),
            odds=importlib.import_module("live_odds"),
            lean=importlib.import_module("lean"),
        )


def play(suite: SimpleNamespace, **given: str) -> dict[str, str]:
    replay = importlib.import_module("replay")
    row = dict.fromkeys((*replay.FIELDS, *suite.cases.EXTRA), "")
    return row | {"posteam": "H", "defteam": "A"} | given


def credited(suite: SimpleNamespace, *rows: dict[str, str]) -> dict[int, Counter[int]]:
    ids = {"passer": 1, "catcher": 2, "runner": 3, "kicker": 4}
    lines: dict[int, Counter[int]] = {}
    for row in rows:
        for _, player, stats in suite.cases.ledger(row, 0, (-16001, -16002), ids):
            line = lines.setdefault(player, Counter())
            for stat, count in stats:
                line[stat] += count
    return lines


def test_a_touchdown_and_its_try_reach_both_sides(suite: SimpleNamespace) -> None:
    lines = credited(
        suite,
        play(
            suite,
            pass_attempt="1",
            complete_pass="1",
            passing_yards="20",
            yards_gained="20",
            pass_touchdown="1",
            td_team="H",
            passer_player_id="passer",
            receiver_player_id="catcher",
        ),
        play(
            suite,
            two_point_attempt="1",
            two_point_conv_result="success",
            pass_attempt="1",
            passer_player_id="passer",
            receiver_player_id="catcher",
        ),
    )
    assert lines[-16002] == {120: 8, 127: 20}
    # Eight points allowed is worth 3 and 20 yards allowed 5.
    assert suite.cases.points((lines,), {1: 1, 2: 3, -16002: 16}) == pytest.approx(
        {1: 0.8 + 4 + 2, 2: 1 + 2 + 6 + 2, -16002: 8}
    )


def test_an_interception_run_back_is_the_defenses(suite: SimpleNamespace) -> None:
    row = play(
        suite,
        pass_attempt="1",
        interception="1",
        yards_gained="0",
        td_team="A",
        passer_player_id="passer",
        receiver_player_id="catcher",
    )
    defense = credited(suite, row)[-16002]
    assert (defense[95], defense[103], defense[120]) == (1, 1, 0)


def test_a_situation_is_read_before_the_snap(suite: SimpleNamespace) -> None:
    final_drive = State(22, -7, 8, 3, 3, 0, 2)
    assert set(suite.cases.labels(final_drive, 4, False)) == {
        "Q4",
        "5:00 left",
        "needs a TD, last 2:00",
        "needs a TD, last 0:30, inside the 20",
    }
    assert not {"leads by 1-8, last 2:00", "needs a TD, last 2:00"} & set(
        suite.cases.labels(State(100, -10, 50, 1, 10, 3, 3), 4, False)
    )
    assert "quarterback replaced, within 16" not in set(
        suite.cases.labels(State(2000, -17, 50, 1, 10, 3, 3), 2, True)
    )


def past(suite: SimpleNamespace, stamps: list[float]) -> Any:
    states = [(i, 1, None, 0, (0, 0), at, False) for i, at in enumerate(stamps)]
    return suite.cases.Past(
        key="",
        kickoff=100.0,
        clubs=(1, 2),
        sides=({-16001: {}}, {-16002: {}}),
        positions={-16001: 16, -16002: 16},
        absent=frozenset(),
        receives_second=0,
        plays=[[]],
        states=states,
        over=900.0,
        downs=[],
    )


def test_a_moment_never_shows_a_later_down(suite: SimpleNamespace) -> None:
    # The last down is stamped long before it was played.
    game = past(suite, [110, 200, 300, 150])
    assert [game.at(t) for t in (90, 105, 110, 250, 301, 901)] == [
        None,
        None,
        0,
        1,
        3,
        -1,
    ]


def test_replayed_usage_stops_before_the_current_down(suite: SimpleNamespace) -> None:
    game = past(suite, [110, 200])
    rows = [
        play(suite, away_team="A", fixed_drive="1", ydstogo="10"),
        play(suite, away_team="A", fixed_drive="1", ydstogo="1"),
    ]
    game.plays = [[(0, 1, [(0, 1)]), (0, 2, [(58, 1)])], [(0, 3, [(23, 1)])]]
    game.downs = list(suite.cases.opportunities(rows, game.plays))
    assert game.snapshot(0).opportunities == ((), ())
    assert game.snapshot(1).opportunities == (
        (Opportunity(1, passer=1, target=2, distance=10),),
        (),
    )


def test_a_shutout_counts_once_the_game_has_begun(suite: SimpleNamespace) -> None:
    game = past(suite, [110])
    score = suite.cases.points
    assert score(game.lines(0), game.positions) == {-16001: 0, -16002: 0}
    assert score(game.lines(1), game.positions) == {-16001: 10, -16002: 10}


def test_a_stopped_clock_is_seen(suite: SimpleNamespace) -> None:
    before = play(suite, game_seconds_remaining="30", defteam_timeouts_remaining="2")
    same = {**before, "game_seconds_remaining": "22"}
    assert not suite.cases._paused(before, same)
    assert suite.cases._paused(before, {**same, "defteam_timeouts_remaining": "1"})
    assert suite.cases._paused(
        {**before, "game_seconds_remaining": "131"},
        {**before, "game_seconds_remaining": "120"},
    )


def test_every_pairing_matches_counting_them(suite: SimpleNamespace) -> None:
    rng = np.random.default_rng(3)
    parts = [np.round(rng.integers(-300, 300, 12) * 0.02, 2) for _ in range(3)]
    sums = [round(float(sum(runs)), 2) for runs in product(*parts)]
    counted = np.mean([1 if s > 0 else 0.5 if s == 0 else 0 for s in sums])
    assert suite.odds.every_pairing(parts) == pytest.approx(counted)


def test_errors_are_judged_by_whole_weeks(suite: SimpleNamespace) -> None:
    values = np.array([1.0, 1.0, 1.0, 3.0, 3.0, 3.0])
    together = suite.odds.clustered(np.array([1, 1, 1, 2, 2, 2]), values)
    apart = suite.odds.clustered(np.arange(6), values)
    assert together[0] == apart[0] == 2
    assert together[1] == pytest.approx(1.96)
    assert apart[1] < together[1]


def test_scores_agree_with_a_large_sample(suite: SimpleNamespace) -> None:
    draws = np.random.default_rng(1).normal(10, 4, 200_000)
    exact = suite.odds.normal_crps(10, 4, 13)
    assert suite.odds.crps(draws, 13) == pytest.approx(exact, abs=0.02)
    assert suite.odds.normal_crps(10, 0, 13) == 3


def test_a_short_game_is_judged_by_his_recent_ones(suite: SimpleNamespace) -> None:
    snaps = {7: {202401: 0.8, 202402: 0.7, 202403: 0.0, 202404: 0.9, 202405: 0.3}}

    def cut_short(week: int) -> bool | None:
        start = suite.lean.Start(week, 2, 7, 15.0, 0.0, 0.0, 45.0, False)
        result: bool | None = suite.lean.cut_short(start, snaps)
        return result

    # A week without a snap says nothing of his usual share.
    assert cut_short(202405) is True
    assert cut_short(202404) is None
    assert cut_short(202406) is None
