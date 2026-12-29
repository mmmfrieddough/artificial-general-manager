"""Keep the order of a player's work separate from injury evidence."""

from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
from fantasy_engine.nfl_model import Opportunity, State, totals
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.projection_model import QB, RB
from test_nfl_model import matchup


def forecast(*plays: Opportunity, injured: bool = False) -> Forecast:
    snap = matchup(State(1000, -3, 65, 1, 10, 2, 2))
    home = {**snap.sides[0], 6: Counter({23: 7, 24: 27})}
    used: dict[int, Counter[int]] = {}
    for play in plays:
        for pid, stat in [(play.runner, 23), (play.passer, 0), (play.target, 58)]:
            if pid:
                used.setdefault(pid, Counter())[stat] += 1
    return Forecast(
        replace(
            snap,
            sides=(home, snap.sides[1]),
            positions={**snap.positions, 6: RB},
            recorded=(used, {}),
            opportunities=(plays, ()),
            injuries={4: 6} if injured else {},
        ),
        season=2026,
        week=8,
    )


def test_a_busy_drive_without_the_lead_back_changes_the_distribution() -> None:
    lead = Opportunity(1, runner=4)
    relief = Opportunity(2, runner=6)
    early = forecast(lead, *[relief] * 6)
    recent = forecast(*[replace(relief, drive=1)] * 6, replace(lead, drive=2))
    assert early.recorded == recent.recorded
    first, _ = early.draw_batch(range(BLOCK), 8, {})
    last, _ = recent.draw_batch(range(BLOCK), 8, {})

    def unused(stats: dict[int, dict[int, np.ndarray]]) -> float:
        return float(((stats[4][23] + stats[4][58]) == 0).mean())

    assert unused(first) > unused(last) + 0.05
    assert first[6][23].mean() > last[6][23].mean()
    for stat in (0, 23):
        np.testing.assert_array_equal(first[1][stat], last[1][stat])
    for one, two in zip(
        early.outcomes(range(BLOCK), 8), recent.outcomes(range(BLOCK), 8), strict=True
    ):
        assert one.drives == two.drives
        assert totals(one.lines[0]) == totals(two.lines[0])
        assert one.lines[1] == two.lines[1]


@pytest.mark.parametrize("player", [2, 3, 4])
def test_a_players_absence_does_not_lower_his_usage_on_return(player: int) -> None:
    first = Opportunity(1, passer=1, target=player)
    other = Opportunity(2, passer=1, target=3 if player == 2 else 2)
    missed = replace(other, missing=frozenset({player}))
    before = forecast(first).rosters[0]
    back = forecast(first, *[missed] * 8).rosters[0]
    active = forecast(first, *[other] * 8).rosters[0]
    row = np.flatnonzero(before.ids == player)[0]
    assert before.stopped[row] == back.stopped[row] == 0
    assert active.stopped[row] > 0
    np.testing.assert_array_equal(before.change[:, row], back.change[:, row])
    if player == 4:
        hurt = forecast(first, *[other] * 8, injured=True).rosters[0]
        assert hurt.stopped[row] == 0 and row in hurt.returns


@pytest.mark.parametrize("target", [2, 99])
def test_unrecorded_missed_targets_do_not_erase_earlier_work(target: int) -> None:
    downs = (Opportunity(1, target=4), Opportunity(1, target=2))
    snap = replace(
        matchup(State(1000, -3, 65, 1, 10, 2, 2)),
        recorded=({4: Counter({58: 1}), 2: Counter({58: 1})}, {}),
        opportunities=(downs, ()),
    )
    missed = Opportunity(2, target=target, missing=frozenset({4}))
    later = replace(snap, opportunities=((*downs, missed), ()))
    before = Forecast(snap, season=2026, week=8).rosters[0]
    after = Forecast(later, season=2026, week=8).rosters[0]
    np.testing.assert_array_equal(before.change, after.change)


def test_a_blowout_does_not_send_the_starter_back_in_for_his_backup() -> None:
    snap = matchup(State(550, -28, 50, 1, 10, 3, 3))
    snap = replace(
        snap,
        score=(35, 7),
        sides=({**snap.sides[0], 6: Counter()}, snap.sides[1]),
        positions={**snap.positions, 6: QB},
        opportunities=((Opportunity(10, passer=6, distance=10),), ()),
    )
    f = Forecast(snap, season=2026, week=10)
    assert f.rosters[0].resting_qb
    stats, _ = f.draw_batch(range(BLOCK), 3, {})
    assert stats[6][0].sum() > 0
    # An independent departure can still take the replacement out.
    assert np.mean(stats.get(1, {}).get(0, np.zeros(BLOCK)) > 0) < 0.05
