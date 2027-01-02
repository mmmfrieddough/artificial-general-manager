"""A quarterback change affects the drive and follows the same snaps into the box score."""

from collections import Counter
from dataclasses import replace

import numpy as np
from fantasy_engine.nfl_model import Opportunity, Snapshot, State
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.allocate import allocate
from fantasy_engine.play_by_play.simulation import (
    BLOCK,
    BLOCKED,
    CATCH,
    DRIVE,
    GAIN,
    KIND,
    KNEEL,
    PASSER,
    PICK,
    RELIEF,
    RUSH,
    SACK,
    SCRAMBLE,
    SPIKE,
    STARTER,
    TD,
    TEAM,
)
from fantasy_engine.projection_model import QB
from test_nfl_model import matchup


def game(*, live: bool = True) -> Snapshot:
    snap = matchup(State(2100, -3, 65, 1, 10, 2, 2) if live else None)
    return replace(
        snap,
        positions={**snap.positions, 6: QB},
        sides=({**snap.sides[0], 6: Counter()}, snap.sides[1]),
        opportunities=((Opportunity(3, passer=6, distance=10),) if live else (), ()),
    )


def test_only_an_identified_replacement_uses_his_earlier_passing_line() -> None:
    snap = game()

    def paths(s: Snapshot, attempts: int) -> np.ndarray:
        prior = {6: {0: attempts, 1: 15, 3: 125, 20: 1, 64: 4}}
        f = Forecast(replace(s, prior_passers=prior), season=2026, week=3)
        return f.paths(0, 7)[1]

    assert not np.array_equal(paths(snap, 30), paths(snap, 0))
    np.testing.assert_array_equal(paths(snap, 14), paths(snap, 0))
    returned = replace(snap, returned=frozenset({1}), passer_start=(1, 0))
    for state in (returned, game(live=False)):
        np.testing.assert_array_equal(paths(state, 30), paths(state, 0))


def test_the_starter_resumes_his_offense_after_five_missed_downs() -> None:
    f = Forecast(replace(game(), injuries={1: 2}), season=2026, week=3)
    f.rosters[0].returns[0] = (2, np.array([0, 0, 1, 0]))
    f.fit = {**f.fit, "exits": np.zeros(1)}
    slot, z = f.paths(0, 42)
    play = (z[:, TEAM] == 0) & (
        (z[:, KIND] <= SCRAMBLE) | np.isin(z[:, KIND], [KNEEL, SPIKE])
    )
    for i in range(BLOCK):
        status = z[play & (slot == i), PASSER]
        assert np.all(status[:3] == RELIEF)
        assert status[3] == STARTER
    stats, _ = f.draw_batch(range(BLOCK), 42, {})
    throws = play & (
        ((z[:, KIND] >= CATCH) & (z[:, KIND] <= PICK)) | (z[:, KIND] == SPIKE)
    )
    for pid, mask in ((1, z[:, PASSER] == STARTER), (6, z[:, PASSER] != STARTER)):
        np.testing.assert_array_equal(
            stats[pid][0], np.bincount(slot[throws & mask], minlength=BLOCK)
        )


def test_a_departure_from_kickoff_changes_the_plays_and_credits_the_new_qb() -> None:
    f = Forecast(game(live=False), season=2026, week=10)
    f.fit = {**f.fit, "exits": np.array([1800])}
    slot, z = f.paths(0, 23)
    home = z[:, TEAM] == 0
    backup = home & (z[:, PASSER] == RELIEF)
    assert backup.any() and (home & ~backup).any()
    stats, _ = f.draw_batch(range(BLOCK), 23, {})
    for kind, stat in [(CATCH, 1), (SACK, 64), (PICK, 20)]:
        expected = np.bincount(slot[backup & (z[:, KIND] == kind)], minlength=BLOCK)
        np.testing.assert_array_equal(stats[6][stat], expected)
    scrambles = backup & np.isin(z[:, KIND], [SCRAMBLE, KNEEL])
    extra = stats[6][23] - np.bincount(slot[scrambles], minlength=BLOCK)
    assert np.all(extra >= 0) and scrambles.any()
    assert 0.02 < extra.sum() / np.sum(backup & (z[:, KIND] == RUSH)) < 0.12
    f.rosters[0].shift.fill(0)
    assert not np.array_equal(z, f.paths(0, 23)[1])


def test_the_pregame_fill_in_can_himself_leave_midgame() -> None:
    snap = game(live=False)
    home = {**snap.sides[0], 7: Counter()}
    f = Forecast(
        replace(snap, sides=(home, snap.sides[1]), positions={**snap.positions, 7: QB}),
        season=2026,
        week=10,
    )
    f.fit = {**f.fit, "exits": np.array([1800])}
    f = f.without({1})
    slot, z = f.paths(0, 23)
    stats, _ = f.draw_batch(range(BLOCK), 23, {})
    assert 1 not in stats
    throws = (z[:, TEAM] == 0) & (
        ((z[:, KIND] >= CATCH) & (z[:, KIND] <= PICK)) | (z[:, KIND] == SPIKE)
    )
    for pid, mask in ((6, z[:, PASSER] == STARTER), (7, z[:, PASSER] != STARTER)):
        np.testing.assert_array_equal(
            stats[pid][0], np.bincount(slot[throws & mask], minlength=BLOCK)
        )


def test_the_passer_takes_the_entire_scramble_even_when_the_starter_returns() -> None:
    f = Forecast(game(live=False), season=2026, week=3)
    snaps = np.zeros((3, BLOCKED + 1), np.int16)
    snaps[:, KIND] = SCRAMBLE
    snaps[:, DRIVE] = 1
    snaps[:, GAIN] = [5, 10, 2]
    snaps[:, TD] = [0, 0, 1]
    snaps[:, PASSER] = [STARTER, RELIEF, STARTER]
    stats, _, _ = allocate(
        (np.zeros(3, int), snaps),
        0,
        f.rosters[0],
        f.fit,
        f.seconds,
        True,
        {},
        np.random.default_rng(55),
    )
    for pid, expected in [(1, (2, 7, 1)), (6, (1, 10, 0))]:
        assert (
            tuple(stats[pid].get(k, np.zeros(BLOCK))[0] for k in (23, 24, 25))
            == expected
        )


def test_scramble_rate_follows_the_passer_on_the_field() -> None:
    def scrambles(
        live: bool, carries: int, yards: int, attempts: int = 30
    ) -> tuple[int, float]:
        snap = game(live=live)
        line = {23: carries, 24: yards}
        if live:
            snap = replace(snap, prior_passers={6: {0: attempts, **line}})
        else:
            home = {**snap.sides[0], 1: {**snap.sides[0][1], **line}}
            snap = replace(snap, sides=(home, snap.sides[1]))
        f = Forecast(snap, season=2026, week=3)
        _, z = f.paths(0, 55)
        gains = z[(z[:, TEAM] == 0) & (z[:, KIND] == SCRAMBLE), GAIN]
        return len(gains), float(gains.mean())

    for live in (True, False):
        mobile, long = scrambles(live, 8, 44)
        pocket, short = scrambles(live, 2, 3)
        assert mobile > 2 * pocket and long > short
    assert scrambles(True, 8, 44, 14) == scrambles(True, 2, 3, 14)
