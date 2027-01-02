"""Players in doubt who play a limited role in a simulated game."""

from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
from fantasy_engine.nfl_model import Opportunity, State, totals
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.parameters import parameters
from fantasy_engine.play_by_play.roles import role_chances
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.projection_model import TE
from test_game_injuries import club, drawn

FIT, _ = parameters(2026)
STATE = State(1800, -3, 65, 1, 10, 3, 3)


def test_most_of_his_games_do_not_change_and_the_football_never_does() -> None:
    usual = Forecast(club(), season=2026, week=10)
    doubt = Forecast(replace(club(), questionable=frozenset({2})), season=2026, week=10)
    # Who gets hurt depends on who is on the field, so injuries would differ too.
    for roster in (*usual.rosters, *doubt.rosters):
        roster.risk[:] = 0
    less = same = 0
    for one, two in zip(drawn(usual), drawn(doubt), strict=True):
        before, after = (run.lines[0].get(2, Counter())[58] for run in (one, two))
        assert after <= before
        less += after < before
        same += one.lines == two.lines
        assert one.drives == two.drives
        assert one.lines[1] == two.lines[1]
        assert totals(one.lines[0]) == totals(two.lines[0])
    assert same > 0.75 * (8 * BLOCK)
    assert 0.1 < less / (8 * BLOCK) < 0.25


@pytest.mark.parametrize("player", [1, 4])
def test_only_a_back_receiver_or_tight_end_can_have_one(player: int) -> None:
    doubt = replace(club(), questionable=frozenset({player}))
    assert bool(Forecast(doubt, season=2026, week=10).rosters[0].limited) == (
        player == 4
    )


def test_his_work_so_far_says_which_role_he_is_in() -> None:
    def usual(count: int, seconds: int) -> float:
        return float(role_chances(count, 8, seconds, FIT)[0])

    before = float(FIT["limited"][0])
    assert role_chances(0, 0, 3600, FIT)[0] == before
    assert usual(8, 1800) > before > usual(3, 1800) > usual(0, 1800)
    snap = replace(club(STATE), questionable=frozenset({4}))
    worked, quiet = (
        replace(snap, recorded=({4: Counter({23: n}), 6: Counter({23: 20 - n})}, {}))
        for n in (17, 3)
    )
    chances = [
        next(iter(Forecast(s, season=2026, week=10).rosters[0].limited.values()))[0]
        for s in (worked, quiet)
    ]
    assert chances[0] > before > chances[1]
    assert np.isclose(role_chances(3, 8, 0, FIT).sum(), 1)


def test_work_while_he_was_out_hurt_is_not_held_against_him() -> None:
    throws = [
        Opportunity(i // 5, passer=1, target=2 if i < 5 else 7) for i in range(15)
    ]
    away = [
        replace(t, missing=frozenset({2})) if i > 4 else t for i, t in enumerate(throws)
    ]
    usual = []
    for downs in (throws, away):
        snap = replace(
            club(STATE),
            questionable=frozenset({2}),
            recorded=({2: Counter({58: 5}), 7: Counter({58: 10})}, {}),
            opportunities=(tuple(downs), ()),
        )
        rosters = Forecast(snap, season=2026, week=10).rosters
        usual.append(next(iter(rosters[0].limited.values()))[0])
    assert usual[1] > usual[0]


def test_a_starting_passer_listed_as_a_tight_end_keeps_his_passes() -> None:
    snap = replace(club(), questionable=frozenset({1}))
    snap = replace(snap, positions={**snap.positions, 1: TE})
    assert not Forecast(snap, season=2026, week=10).rosters[0].limited
