"""Use dropbacks to distinguish a change at quarterback from a package play."""

from dataclasses import replace

import pytest
from fantasy_engine.nfl_model import Opportunity, Snapshot
from fantasy_engine.play_by_play.passer import active_passer
from fantasy_engine.projection_model import QB
from test_nfl_model import matchup


def offense(*plays: Opportunity) -> Snapshot:
    snap = matchup()
    return replace(
        snap,
        positions={**snap.positions, 6: QB},
        opportunities=(plays, ()),
    )


@pytest.mark.parametrize("distance", [0, 1, 2])
def test_short_yardage_and_unknown_distance_need_a_second_dropback(
    distance: int,
) -> None:
    run = Opportunity(1, runner=6, distance=1)
    throw = Opportunity(1, passer=6, distance=distance)
    sack = Opportunity(2, sack=6, distance=distance)
    for one in (throw, sack):
        assert active_passer(offense(run, one, run), 0, 1) == 0
    assert active_passer(offense(throw, run, sack), 0, 1) == 6
    assert active_passer(offense(throw, Opportunity(2, passer=1), sack), 0, 1) == 0


def test_a_regular_dropback_identifies_the_passer_even_without_a_completion() -> None:
    for play in (
        Opportunity(1, passer=6, distance=8),
        Opportunity(1, sack=6, distance=9),
    ):
        assert active_passer(offense(play), 0, 1) == 6
        assert active_passer(offense(play, Opportunity(2, passer=1)), 0, 1) == 0
    direct = Opportunity(1, runner=3, distance=8)
    trick = Opportunity(1, passer=3, distance=8)
    assert active_passer(offense(direct, trick, trick), 0, 1) == 0


def test_a_reported_return_ends_relief_before_the_starter_throws() -> None:
    relief = Opportunity(1, passer=6, distance=1, missing=frozenset({1}))
    snap = replace(offense(relief), injuries={1: 1})
    assert active_passer(snap, 0, 1) == 6
    back = replace(
        snap,
        injuries={},
        returned=frozenset({1}),
        passer_start=(1, 0),
    )
    assert active_passer(back, 0, 1) == 0
    sacked = replace(
        back, opportunities=((relief, Opportunity(2, sack=6, distance=10)), ())
    )
    assert active_passer(sacked, 0, 1) == 6


def test_a_return_without_an_injury_report_also_resets_the_passer() -> None:
    before = Opportunity(1, passer=6, distance=9)
    later = replace(
        offense(before, Opportunity(2, passer=6, distance=1)),
        returned=frozenset({1}),
        passer_start=(1, 0),
    )
    assert active_passer(later, 0, 1) == 0
