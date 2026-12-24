"""Small joint draws with known field position, credits, and availability."""

import importlib
import json
import lzma
import sys
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from random import Random
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from fantasy_engine.nfl_model import (
    RECEIVER,
    STATS,
    Gains,
    Model,
    Snapshot,
    State,
    compatible_drive,
    sample_weights,
)


@pytest.fixture
def game(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.syspath_prepend(
        Path(__file__).parents[1] / "tools" / "espn-projection-model"
    )
    with patch.dict(sys.modules):
        j, c, r, sc, batch = (
            importlib.import_module(name)
            for name in ("joint", "game_cases", "replay", "scorecard", "game_draw")
        )
    home = {
        1: Counter({0: 30, 1: 20, 3: 210, 4: 1, 23: 3, 24: 8}),
        2: Counter({53: 14, 42: 150, 43: 1, 58: 19}),
        3: Counter({53: 6, 42: 60, 43: -0.1, 58: 10, 23: 19, 24: 80}),
        4: Counter({84: 2}),
        5: Counter(),
        -16001: Counter({99: 3}),
    }
    away = {p + 10 if p > 0 else p - 1: line.copy() for p, line in home.items()}
    pos = {1: c.QB, 2: c.WR, 3: c.RB, 4: c.K, 5: c.QB, -16001: c.DST}
    pos.update({p + 10 if p > 0 else p - 1: role for p, role in pos.items()})
    snap = Snapshot("2025_12_A_H", (home, away), pos, None, None, (0, 0), ({}, {}))
    base = {
        **dict.fromkeys((*r.FIELDS, *c.EXTRA), ""),
        "away_team": "A",
        "posteam": "H",
        "qtr": "4",
        "game_seconds_remaining": "17",
        "down": "4",
        "score_differential": "-7",
        "yardline_100": "11",
        "ydstogo": "11",
        "posteam_timeouts_remaining": "0",
        "defteam_timeouts_remaining": "0",
        "posteam_score": "0",
        "defteam_score": "7",
        "fixed_drive": "1",
    }
    td = dict(
        base,
        pass_attempt="1",
        complete_pass="1",
        pass_touchdown="1",
        passing_yards="11",
        receiver_player_id="wr",
        passer_player_id="qb",
    )

    def build(rows: list[dict[str, str]]) -> Model:
        history = c.ledger(
            "old", snap.sides, rows, {"qb": 1, "wr": 2, "sub": 5, "k": 4}, Counter()
        )
        with patch.object(
            j, "archive", return_value=[("old", snap.sides, pos, rows, history)]
        ):
            packed = j.pack(j.fit(None, {}))
        return Model(json.loads(lzma.decompress(packed)))

    return SimpleNamespace(
        j=j,
        c=c,
        sc=sc,
        batch=batch.draw_batch,
        build=build,
        snap=snap,
        base=base,
        td=td,
    )


def test_possession_changes_and_batch_order_preserve_one_shared_box(
    game: SimpleNamespace,
) -> None:
    model = game.build([game.td])
    pre = game.snap
    live = replace(pre, state=State(17, -7, 8, 4, 8, 0, 0), offense=1, score=(7, 0))
    original = deepcopy(live)
    a, b = model.prepare(pre), model.prepare(live)
    second, first, again = game.batch([(4, b), (1, a), (4, b)], seed=234)
    assert second == again == b.draw(4, 234)
    assert first.drives == (1, 0) and first.lines[0][1][3] == 11
    assert second.drives == (0, 0) and second.lines[1][11][3] == 8
    assert second.lines[1][12][42] == 8
    assert second.lines[1][12][43] == 1
    assert second.lines[0] == {-16001: Counter()}
    assert original == live and live.sides[1][13][43] < 0
    game.sc.validate(second, live.sides)
    assert list(model.predict(live, 2, 100)) == [b.draw(i, 100) for i in range(2)]


def test_a_moved_touchdown_counts_at_its_new_distance(game: SimpleNamespace) -> None:
    far = dict(game.td, passing_yards="42", yardline_100="42")
    model = game.build([far])
    for yardline, short, long in ((38, 1, 0), (50, 0, 1)):
        state = State(17, -7, yardline, 4, 11, 0, 0)
        out = model.prepare(replace(game.snap, state=state, offense=0)).draw(0)
        passer, receiver = out.lines[0][1], out.lines[0][2]
        assert passer[3] == receiver[42] == yardline
        assert (passer[178], passer[15], passer[16]) == (short, long, long)
        assert (receiver[186], receiver[45], receiver[46]) == (short, long, long)


def test_availability_and_a_finished_game(game: SimpleNamespace) -> None:
    model = game.build([game.td])
    snap = game.snap
    draw = model.prepare(snap, unavailable={1, 2}).draw(1)
    assert 1 not in draw.lines[0] and 2 not in draw.lines[0]
    assert draw.lines[0][5][3] == draw.lines[0][3][42] == 11
    no_receiver = model.prepare(snap, unavailable={2, 3}).draw(1)
    assert no_receiver.lines[0][0][42] == 11
    game.sc.validate(no_receiver, snap.sides)
    end = replace(snap, state=State(0, 0, 1, 1, 1, 1, 1), offense=0)
    final = model.prepare(end).draw(1)
    assert final.drives == (0, 0)
    assert final.lines == ({-16001: Counter()}, {-16002: Counter()})


def test_kicks_follow_current_field_and_have_misses_even_with_only_made_neighbor(
    game: SimpleNamespace,
) -> None:
    kick = dict(
        game.base,
        field_goal_result="made",
        kick_distance="29",
        kicker_player_id="k",
        score_differential="-3",
    )
    model = game.build([kick])
    model.kicks = game.j.kicks([(25, 1)] * 9 + [(25, 0), (55, 1), (55, 0)])
    assert model.kicks.chance(25) > model.kicks.chance(55)
    state = State(17, -3, 37, 4, 10, 0, 0)
    live = replace(game.snap, state=state, offense=0)
    made = set()
    for draw in model.predict(live, 32, 5):
        game.sc.validate(draw, live.sides)
        line = draw.lines[0][4]
        assert line[75] == line[84] == 1 and line[81] == 0
        assert (line[199], line[202], line[216]) == (1, 0, 55)
        assert line[74] == line[198] and line[214] == 55 * line[74]
        made.add(line[74])
    assert made == {0, 1}
    longer = replace(live, state=replace(state, yardline=42))
    for draw in model.predict(longer, 4, 5):
        game.sc.validate(draw, live.sides)
        line = draw.lines[0][4]
        assert (line[199], line[202], line[216]) == (0, 1, 60)
    with pytest.raises(ValueError, match="support"):
        model.prepare(replace(live, state=replace(state, yardline=80)))


def test_same_clock_avoids_extra_snap_before_expiry_and_another_try_on_fourth_and_goal(
    game: SimpleNamespace,
) -> None:
    first = dict(
        game.td, pass_touchdown="0", passing_yards="4", game_seconds_remaining="9"
    )
    last = dict(game.td, game_seconds_remaining="3")
    model = game.build([first, last])
    for seconds in (3, 7, 9):
        state = State(seconds, -7, 5, 4, 5, 0, 0)
        snap = replace(game.snap, state=state, offense=0)
        assert model.prepare(snap).draw(0).lines[0][1][0] == 1


def test_substitution_and_kneel_follow_the_quarterback(game: SimpleNamespace) -> None:
    pass_play = dict(
        game.td, complete_pass="0", pass_touchdown="0", receiver_player_id=""
    )
    kneel = dict(
        game.base,
        rush_attempt="1",
        rush_touchdown="0",
        rushing_yards="-1",
        qb_kneel="1",
        rusher_player_id="sub",
    )
    rows = [pass_play] * 3 + [dict(pass_play, passer_player_id="sub")] * 3 + [kneel]
    model = game.build(rows)
    lines = model.prepare(game.snap).draw(1).lines[0]
    assert lines[1][0] == lines[5][0] == 3
    assert lines[5][23] == 1 and lines[5][24] == -1
    history = game.c.ledger(
        "old", game.snap.sides, rows, {"qb": 1, "sub": 5}, Counter()
    )
    snapshots = list(
        game.c.cases(
            "old", game.snap.sides, game.snap.positions, rows, history, every=True
        )
    )
    assert snapshots[4][2].recent_passers[0] == (1, 1, 1)
    assert snapshots[-1][2].recent_passers[0] == (5, 5, 5)
    observed = replace(game.snap, recent_passers=((5, 5, 5), ()))
    single = game.build([pass_play])
    assert sum(5 in draw.lines[0] for draw in single.predict(observed, 100, 3)) > 75


def test_usage_and_gain_mix_change_which_player_receives_a_credit(
    game: SimpleNamespace,
) -> None:
    seen = game.j.Touches()
    side = game.snap.sides[0]
    for _ in range(100):
        seen.observe(RECEIVER, 2, game.c.RB, side[3])
        seen.observe(RECEIVER, 25, game.c.WR, side[2])
    model = game.build([game.td])
    model.gains = Gains(seen.counts, model.gains.unlisted, model.gains.kneels)
    hot = replace(game.snap, recorded=({3: Counter({58: 12})}, {}))
    before = model.prepare(game.snap).rosters[0]
    after = model.prepare(hot).rosters[0]
    key = RECEIVER, 3
    assert after.rates[key][0] > before.rates[key][0]
    rng = Random(27)
    factors = dict.fromkeys(before.rates, 1.0)

    def catches(yards: int, rest: bool = False) -> int:
        cumulative: dict[Any, list[float]] = {}
        return sum(
            before.choose(
                rng,
                RECEIVER,
                53,
                ((42, yards),),
                factors,
                False,
                before.resting(0.3 if rest else 0.6),
                cumulative,
            )
            == 3
            for _ in range(300)
        )

    assert catches(2) > catches(25)
    assert catches(2, True) == 0
    assert before.resting(0.1) == {2, 3}


def test_resampling_uses_both_projections_and_limits_sparse_support(
    game: SimpleNamespace,
) -> None:
    width = 2 * len(STATS)
    boxes = [(i,) + (0,) * (width - 1) for i in range(1, 6)]
    fit = game.j.balance(boxes, boxes)
    assert fit.coefficients(boxes[-1])[0] > 0 > fit.coefficients(boxes[0])[0]
    weights = sample_weights([1000] + [0] * 39)
    probs = [(b - a) / weights[-1] for a, b in zip([0.0, *weights], weights)]
    assert probs[0] > probs[1] and 1 / sum(x * x for x in probs) >= 20


def test_scoring_snap_survives_expiry_without_the_later_possession(
    game: SimpleNamespace,
) -> None:
    extra = dict(
        game.base,
        extra_point_result="good",
        down="",
        kick_distance="33",
        game_seconds_remaining="5",
        kicker_player_id="k",
    )
    later = dict(game.td, game_seconds_remaining="2", fixed_drive="2", posteam="A")
    model = game.build([game.td, extra, later])
    state = State(12, -7, 11, 4, 11, 0, 0)
    live = replace(game.snap, state=state, offense=0)
    out = model.prepare(live).draw(0)
    assert out.lines[0][1][4] == out.lines[0][4][86] == 1
    assert out.drives == (0, 0)
    assert out.lines[1] == {-16002: Counter()}


def test_fourth_down_must_convert_before_another_play_or_field_goal(
    game: SimpleNamespace,
) -> None:
    pass_play = dict(game.td, pass_touchdown="0", passing_yards="2")
    kick = dict(
        game.base,
        field_goal_result="made",
        kick_distance="26",
        kicker_player_id="k",
        game_seconds_remaining="5",
    )
    state = State(17, -3, 8, 4, 3, 0, 0)
    for next_play in (kick, game.td):
        model = game.build([pass_play, next_play])
        path = next(p for p in model.bins[0] if p.sample.start == 0)
        assert not compatible_drive(path, state)
        assert not compatible_drive(path, replace(state, distance=8))
        assert compatible_drive(path, replace(state, distance=1))


def test_trailing_kneel_must_set_up_a_kick(game: SimpleNamespace) -> None:
    kneel = dict(
        game.base,
        rush_attempt="1",
        rush_touchdown="0",
        rushing_yards="-1",
        qb_kneel="1",
        rusher_player_id="qb",
    )
    kick = dict(
        game.base,
        field_goal_result="made",
        kick_distance="30",
        kicker_player_id="k",
        game_seconds_remaining="2",
    )
    state = State(17, -3, 11, 2, 10, 0, 0)
    live = replace(game.snap, state=state, offense=0)
    with pytest.raises(ValueError, match="support"):
        game.build([kneel]).prepare(live)
    model = game.build([kneel, kick])
    path = next(p for p in model.bins[0] if p.sample.start == 0)
    assert compatible_drive(path, state)
    assert not compatible_drive(path, replace(state, down=4))


def test_season_scores_use_the_standalone_draw_and_keep_recorded_stats(
    game: SimpleNamespace,
) -> None:
    from fantasy_engine import Fixture, Position, Season, Starter, TeamScore
    from fantasy_engine.game_season import GameSeason, Week, draw_scores, game_odds
    from fantasy_engine.scoring import ScoringRule
    from fantasy_engine.season_odds import POINTS_FOR
    from fantasy_engine.uncertain_week import Candidate

    snap = replace(
        game.snap,
        state=State(17, -7, 8, 4, 8, 0, 0),
        offense=0,
        score=(0, 7),
        recorded=({1: Counter({3: 100})}, {11: Counter({3: 104})}),
    )
    model = game.build([game.td])
    forecast = model.prepare(snap)
    season = Season(
        {1: 0, 2: 0},
        [],
        [Fixture(1, 1, 2)],
        [],
        {(1, t): TeamScore(0, 0) for t in (1, 2)},
        1,
        POINTS_FOR,
        False,
    )

    def starter(pid: int) -> Candidate:
        return Candidate(pid, frozenset({0}), Starter(Position.QB, 12), 0)

    week = Week(1, 1, {1: [starter(1)], 2: [starter(11)]})
    p = GameSeason(season, [week], {0: 1}, {3: ScoringRule(0.04)})
    (batch,) = draw_scores([p], {1: [forecast]}, runs=5, seed=42)
    assert batch.points[1, 1].tolist() == [
        (100 + out.lines[0][1][3]) * 0.04 for out in model.predict(snap, 5, 42)
    ]
    assert batch.points[1, 2].tolist() == [4.16] * 5
    assert game_odds(batch).teams[0].title == 1
    assert forecast.without(frozenset({1})).draw(0, 42) == model.prepare(
        snap, unavailable={1}
    ).draw(0, 42)
    assert forecast.draw(0, 42).lines[0][1][3] == 8
