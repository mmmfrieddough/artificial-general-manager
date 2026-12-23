"""Small, hand-scored panels for the offline game forecast comparison."""

import importlib
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest


@pytest.fixture
def suite(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        return SimpleNamespace(
            **{
                name: importlib.import_module(name)
                for name in (
                    "game_cases",
                    "replay",
                    "game_draw",
                    "scorecard",
                    "benchmarks",
                    "evaluate",
                    "compare",
                )
            }
        )


def test_first_snap_has_no_current_credits_and_regulation_excludes_ot(
    suite: SimpleNamespace,
) -> None:
    c = suite.game_cases
    row = {
        **dict.fromkeys((*suite.replay.FIELDS, *c.EXTRA), ""),
        "away_team": "A",
        "qtr": "4",
        "game_seconds_remaining": "15",
        "down": "3",
        "score_differential": "-4",
        "yardline_100": "1",
        "ydstogo": "1",
        "posteam_timeouts_remaining": "0",
        "defteam_timeouts_remaining": "1",
        "posteam_score": "3",
        "defteam_score": "7",
        "posteam": "A",
        "fixed_drive": "1",
        "rush_attempt": "1",
        "rush_touchdown": "1",
        "rushing_yards": "1",
        "rusher_player_id": "visitor",
        "play_id": "123",
    }
    next_play = dict(
        row,
        posteam="H",
        posteam_score="7",
        defteam_score="9",
        score_differential="-2",
        fixed_drive="2",
        play_id="125",
        rush_touchdown="0",
        rusher_player_id="other",
        rushing_yards="-1",
    )
    rows = [row, next_play, dict(next_play, play_id="126"), dict(row, qtr="5")]
    sides = ({1: Counter({23: 10})}, {2: Counter({23: 12})})
    counts: Counter[str] = Counter()

    def fixtures(every: bool) -> list[Any]:
        history = c.ledger("game", sides, rows, {"visitor": 2}, counts)
        return list(
            c.cases("game", sides, {1: c.RB, 2: c.RB}, rows, history, every=every)
        )

    start, away, home = fixtures(False)
    assert counts["unmapped_credits"] == 2
    assert start[3].drives == (1, 1)
    assert start[3].lines[1][2][25] == 1
    assert start[3].lines[0][0][24] == -2
    assert away[:2] == ("need TD", "123")
    assert away[2].score == (7, 3) and away[2].offense == 1
    assert away[2].recorded == ({}, {}) and away[3].drives == (1, 0)
    assert home[2].score == (7, 9) and home[2].recorded[1][2][25] == 1
    assert home[3].lines[1][2][25] == 0 and home[3].drives == (0, 0)
    assert len(fixtures(True)) == 4


def test_draws_enforce_accounting_before_scoring(suite: SimpleNamespace) -> None:
    sides = ({-16001: Counter(), 1: Counter({0: 1, 20: 1})}, {-16002: Counter({95: 1})})
    outcome = suite.game_draw.Outcome(sides, (1, 0))
    suite.scorecard.validate(outcome, sides)
    for stat, amount, reason in [
        (20, 0, "defense"),
        (53, 1, "opportunities"),
        (84, 1, "kicking"),
        (23, -1, "count"),
        (3, 5, "opportunities"),
        (24, 100, "opportunities"),
        (42, 12, "opportunities"),
        (99, 40, "defense"),
        (0, 1.5, "count"),
    ]:
        broken = deepcopy(outcome)
        broken.lines[0][1][stat] = amount
        with pytest.raises(ValueError, match=reason):
            suite.scorecard.validate(broken, sides)
    missing_receiver = deepcopy(outcome)
    missing_receiver.lines[0][1].update({0: 1, 1: 1, 3: 5})
    with pytest.raises(ValueError, match="receiving"):
        suite.scorecard.validate(missing_receiver, sides)
    snap = SimpleNamespace(sides=sides)
    for n in (1, 3):
        with pytest.raises(ValueError, match="expected"):
            suite.evaluate.outcomes(
                lambda *_, count=n: [outcome] * count, snap, [], 2, 3242
            )


def test_distribution_known_scores_and_weekly_blocks(suite: SimpleNamespace) -> None:
    d = suite.scorecard.Distribution()
    for week in ("1", "1", "2", "3"):
        d.add(week, 0, [0, 0, 2, 2], projection=2, reference=[1, 1])
    result = d.report()
    assert result["mean"] == result["rmse"] == 1
    assert result["scaled_rmse"] == 2
    assert result["crps"] == result["zero"] == 0.5
    assert result["zero_brier"] == 0.25
    assert result["gain_interval"] == [50, 50]
    assert result["rms_sd"] == pytest.approx((4 / 3) ** 0.5)
    wide = suite.scorecard.Distribution()
    wide.add("1", 2, list(range(20)))
    assert wide.report()["coverage50"] == 0 and wide.report()["coverage90"] == 1
    assert wide.report()["width90"] == 17


def test_correlations_find_reversed_pair_with_identical_marginals(
    suite: SimpleNamespace,
) -> None:
    sc = suite.scorecard
    pairs: defaultdict[str, Any] = defaultdict(lambda: (sc.Pair(), sc.Pair()))
    qb, wr, opp = (0, "QB.pass_yards"), (0, "WR1.rec_yards"), (1, "WR1.rec_yards")
    for v in (0, 2):
        sc.correlations(
            pairs, {qb: v, wr: v, opp: 2 - v}, {qb: [0, 2], wr: [2, 0], opp: [2, 0]}
        )
    observed, predicted = pairs["stat.same.QB.WR1"]
    assert observed.correlation() == 1 and predicted.correlation() == -1
    assert pairs["stat.opposing.QB.WR1"][0].correlation() == -1


def test_matched_control_and_lineup_draws(suite: SimpleNamespace) -> None:
    bench = suite.benchmarks
    ref = bench.Reference.__new__(bench.Reference)
    ref.errors = [
        {(0, "QB"): i, (0, "WR1"): i, (1, "QB"): i, (1, "WR1"): i} for i in range(10)
    ]
    ref.center = {"QB": 4.5, "WR1": 4.5}
    scores = dict(ref.scores("game", {(0, "QB.ppr"): 10, (0, "WR1.ppr"): 10}, 64, 5))
    a, b = scores.values()
    assert a[0] == b[0] and a[1] != b[1] and sorted(a[1]) == sorted(a[0])
    pool = {
        (str(i), 0, role, 10 * i + j): ([1], [1, 1], [1, 1], [1, 1])
        for i in range(4)
        for j, role in enumerate(suite.game_cases.ROLES)
    }
    matches = list(bench.lineups("week", pool, 10))
    assert len(matches) == 100
    for left, right in matches:
        assert len({p[3] for p in left + right}) == 18
    stats: defaultdict[str, Any] = defaultdict(suite.scorecard.Distribution)
    odds: defaultdict[str, Any] = defaultdict(suite.scorecard.Wins)
    bench.matchups("week", pool, 10, stats, odds)
    assert stats["margin.candidate"].report()["crps"] == 0
    assert odds["candidate"].report()["deciles"][5] == {
        "n": 100,
        "actual": 0.5,
        "forecast": 0.5,
    }


def test_live_forecast_compared_with_clock_and_earned_stats(
    suite: SimpleNamespace,
) -> None:
    c = suite.game_cases
    sides: tuple[dict[int, Counter[int]], ...] = (
        {-16001: Counter()},
        {2: Counter({23: 10, 24: 40, 25: 1}), -16002: Counter()},
    )
    prior: tuple[dict[int, Counter[int]], ...] = ({}, {2: Counter({23: 1, 24: 5})})
    snap = c.Snapshot(
        "2024_01_A_H",
        sides,
        {2: c.RB, -16001: c.DST, -16002: c.DST},
        suite.game_draw.State(1800, -7, 10, 1, 10, 3, 3),
        1,
        (7, 0),
        prior,
    )
    actual = c.Outcome(
        ({-16001: Counter()}, {2: Counter({23: 1, 24: 10, 25: 1}), -16002: Counter()}),
        (0, 0),
    )
    zero = c.Outcome(({-16001: Counter()}, {-16002: Counter()}), (0, 0))
    trace = SimpleNamespace()
    rows: list[list[Any]] = []
    trace.writerow = rows.append
    reference = SimpleNamespace(marginal=lambda *_: [1, 1])
    card = suite.evaluate.Scorecard(reference, 2, 5, trace)

    def predict(request: Any, runs: int, seed: int) -> list[Any]:
        assert (runs, seed) == (2, 5) and request.recorded[1][2][24] == 5
        request.recorded[1][2][24] += 20
        return [actual, zero]

    card.game(predict, [("second half", "100", snap, actual)])
    report = card.report()
    line = next(r for r in rows if r[5] == "RB.rush_yards")
    assert line[6:] == [5, 40, 25, 10, 15]
    td = report["offense_any"]["second half"]["team.td"]
    assert td["brier"] == td["reference_brier"] == 0.25
    assert report["distributions"]["second half"]["team.td.difference"]["actual"] == 1
    report["panel"] = {"candidate": "example", "seed": 5}
    other = deepcopy(report)
    other["panel"]["candidate"] = "other"
    assert all(row[4] == row[5] for row in suite.compare.compare(report, other))
    other["panel"]["seed"] = 4
    with pytest.raises(ValueError, match="settings"):
        list(suite.compare.compare(report, other))


def test_reversal_is_visible_even_when_mean_revision_cancels(
    suite: SimpleNamespace,
) -> None:
    shifts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for current in (7, 13):
        suite.evaluate.movement(shifts, "Q1", "QB.pass_yards", 10, current, 10)
    result = suite.evaluate.transitions(shifts)["Q1"]["QB.pass_yards"]
    assert result["mean_change"] == 0
    assert result["rms_change"] == 3
    assert result["change_times_remaining_error"] == -9


def test_opposing_roles_keep_their_axes_when_possession_flips(
    suite: SimpleNamespace,
) -> None:
    sc = suite.scorecard
    pairs: defaultdict[str, Any] = defaultdict(lambda: (sc.Pair(), sc.Pair()))
    for home, sign in ((0, 1), (1, -1)):
        qb, wr = (home, "QB.pass_yards"), (1 - home, "WR1.rec_yards")
        draws = dict(sorted([(qb, [0, 20]), (wr, [0, 2])]))
        sc.correlations(pairs, {qb: 10 + 10 * sign, wr: 1 + sign}, draws)
    obs, pred = pairs["stat.opposing.QB.WR1"]
    assert obs.correlation() == pred.correlation() == 1
