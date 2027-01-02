"""The box score must not depend on how many runs a consumer asks for at once."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from typing import Any, cast

import numpy as np
import pytest
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.nfl_model import Next, Overtime, State, totals
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.allocate import choose
from fantasy_engine.play_by_play.roster import AVERAGE_KICKER
from fantasy_engine.play_by_play.simulation import (
    BLOCK,
    BLOCKED,
    CATCH,
    CLOCK,
    FG,
    HALF,
    KIND,
    LEAD,
    MADE,
    PENALTY,
    RUSH,
    SACK,
    SCRAMBLE,
    SPECIAL,
    TD,
    TEAM,
)
from fantasy_engine.projection_model import QB, RB, TE, WR
from test_nfl_model import matchup


@pytest.fixture(scope="module")
def prepared() -> Forecast:
    return Forecast(matchup(), season=2026, week=10)


def test_complete_game_credits_and_overtime(prepared: Forecast) -> None:
    results = list(prepared.outcomes(range(BLOCK), 11))
    assert len(results) == BLOCK
    assert len({x.drives for x in results}) > 1
    for draw in results:
        home, away = map(totals, draw.lines)
        for offense, defense in ((home, away), (away, home)):
            assert offense[1] == offense[53] <= offense[58] <= offense[0]
            assert offense[3] == offense[42]
            assert offense[4] == offense[43]
            assert offense[19] == offense[44]
            assert offense[20] == defense[95]
            assert offense[72] == defense[96]
            assert offense[64] == defense[99]
            assert offense[83] + offense[85] == offense[84]
            assert offense[74] + offense[77] + offense[80] == offense[83]
            assert offense[86] + offense[88] == offense[87]
            assert offense[214] + offense[215] == offense[216]
    assert 55 < sum(totals(t)[0] for r in results for t in r.lines) / BLOCK < 80
    for regulation in [True, False]:
        f = Forecast(matchup(), season=2025, week=9, overtime=not regulation)
        _, z = f.paths(0, 3242)
        assert (z[:, HALF].max() == 1) == regulation


@pytest.mark.parametrize("live", [False, True])
def test_each_final_score_is_what_its_own_run_adds_up_to(live: bool) -> None:
    snap = matchup(State(900, -3, 40, 2, 6, 2, 3)) if live else matchup()
    f = Forecast(snap, season=2026, week=10)
    runs = range(BLOCK - 20, BLOCK + 30)
    worth = {4: 6, 25: 6, 63: 6, 83: 3, 86: 1, 19: 2, 26: 2}
    theirs = {105: 6, 98: 2, 206: 2}
    added = [
        [
            sum(totals(side)[k] * v for k, v in worth.items())
            + sum(side[dst][k] * v for k, v in theirs.items())
            for side, dst in zip(run.lines, (-16001, -16002), strict=True)
        ]
        for run in f.outcomes(runs, 11)
    ]
    scores = f.scores(runs, 11)
    np.testing.assert_array_equal(scores - snap.score, added)
    assert len({*map(tuple, scores)}) > 10


def test_a_kick_run_back_scores_for_the_returner_and_his_defense() -> None:
    snap = matchup()
    home = {**snap.sides[0], 2: {**snap.sides[0][2], 101: 1, 102: 1}}
    f = Forecast(replace(snap, sides=(home, snap.sides[1])), season=2026, week=10)
    # Hurt on his first catch, he would miss the kicks after it.
    f.rosters[0].risk[:] = 0
    runs = range(12 * BLOCK)
    sits = np.arange(len(runs)) % 2 == 0
    stats, _ = f.draw_batch(runs, 5, {2: sits})
    scores = f.scores(runs, 5)
    for stat in (101, 102):
        assert not stats[2][stat][sits].any()
        np.testing.assert_array_equal(stats[2][stat][~sits], stats[-16001][stat][~sits])
        assert stats[-16001][stat][sits].any() and stats[-16001][stat][~sits].any()
    for dst, other, side in ((-16001, -16002, 1), (-16002, -16001, 0)):
        line, facing = stats[dst], stats[other]
        parts = [line[k] for k in (93, 101, 102, 103, 104)]
        np.testing.assert_array_equal(line[105], sum(parts))
        # What the other defense scores on a turnover or a safety is not allowed
        # by this one, and what it scores on a kick is.
        free = 6 * (facing[103] + facing[104]) + 2 * (facing[98] + facing[206])
        np.testing.assert_array_equal(line[120], scores[:, side] - free)


@pytest.mark.parametrize("out", [True, False])
def test_an_injury_costs_a_returner_his_kicks_and_a_quiet_game_does_not(
    out: bool,
) -> None:
    snap = matchup()
    home = {**snap.sides[0], 2: {**snap.sides[0][2], 101: 1, 102: 1}}
    f = Forecast(replace(snap, sides=(home, snap.sides[1])), season=2026, week=10)
    roster = f.rosters[0]
    i = int(np.flatnonzero(roster.ids == 2)[0])
    roster.risk[:] = 0
    if out:
        roster.returns[i] = (0, np.eye(4)[3])
    else:
        roster.stopped[i] = 1
    stats, _ = f.draw_batch(range(4 * BLOCK), 5, {})
    line = stats.get(2, {})
    assert 58 not in line
    for stat in (101, 102):
        assert stats[-16001][stat].any()
        returned = line.get(stat, np.zeros(4 * BLOCK))
        assert np.array_equal(returned, stats[-16001][stat] * (not out))


def test_a_better_kicker_misses_less_and_is_blocked_as_often() -> None:
    def kicks(rate: float) -> tuple[float, float]:
        snap = matchup()
        line = {84: 2.0, 83: 2 * rate, 87: 3.0, 86: 2.9}
        for made in (74, 77, 80):
            line |= {made: rate, made + 1: 1.0}
        snap = replace(snap, sides=({**snap.sides[0], 5: line}, snap.sides[1]))
        f = Forecast(snap, season=2026, week=10)
        plays = np.concatenate([f.paths(block, 5)[1] for block in range(24)])
        tried = plays[(plays[:, KIND] == FG) & (plays[:, TEAM] == 0)]
        return float(1 - tried[:, MADE].mean()), float(tried[:, BLOCKED].mean())

    (missed, blocked), (fewer, same) = kicks(0.75), kicks(0.95)
    assert fewer < 0.75 * missed
    assert same == pytest.approx(blocked, rel=0.3)


@pytest.mark.parametrize("season", [2024, 2026])
def test_a_returned_kickoff_opens_overtime_with_a_reply_since_2025(season: int) -> None:
    snap = replace(matchup(State(0, 0, 40, 1, 10, 0, 0)), score=(14, 14))
    f = Forecast(snap, season=season, week=9)
    found = 0
    for block in range(12):
        run, z = f.paths(block, 5)
        first = np.flatnonzero(np.r_[True, run[1:] != run[:-1]])
        for start, end in zip(first, np.r_[first[1:], len(run)], strict=True):
            if z[start, SPECIAL] == 101 and z[start, TD]:
                found += 1
                assert (end - start == 1) == (season == 2024)
    assert found


def test_a_team_near_its_own_goal_line_runs_more_and_is_sacked_less() -> None:
    def first_plays(yardline: int) -> tuple[float, float]:
        f = Forecast(
            matchup(State(2700, -3, yardline, 1, 10, 3, 3)), season=2026, week=9
        )
        kinds = np.concatenate(
            [
                z[np.r_[True, run[1:] != run[:-1]], KIND]
                for run, z in (f.paths(block, 5) for block in range(8))
            ]
        )
        dropped = (kinds >= CATCH) & (kinds <= SCRAMBLE)
        return float(np.mean(kinds == RUSH)), float(np.mean(kinds[dropped] == SACK))

    (near, sacked), (far, usual) = first_plays(98), first_plays(65)
    assert near > far + 0.1
    assert sacked < usual / 1.5


def test_a_penalty_in_the_end_zone_is_a_safety_for_the_defense() -> None:
    f = Forecast(matchup(State(2700, -3, 99, 1, 10, 3, 3)), season=2026, week=9)
    found = 0
    for block in range(8):
        run, z = f.paths(block, 5)
        given = np.flatnonzero((z[:, KIND] == PENALTY) & (z[:, SPECIAL] == 98))
        for play in given:
            after = z[play + 1]
            if run[play + 1] != run[play] or after[HALF] != z[play, HALF]:
                continue
            found += 1
            assert after[TEAM] != z[play, TEAM]
            # LEAD is the offense's own margin, so it changes sign with the ball.
            assert after[LEAD] == 2 - z[play, LEAD]
            assert z[play, CLOCK] - after[CLOCK] <= 5
    assert found


def test_a_finished_game_keeps_its_score() -> None:
    snap = matchup(State(0, -3, 40, 1, 10, 0, 0))
    f = Forecast(snap, season=2026, week=10, up_next=Next.NOTHING)
    assert f.scores(range(3), 1).tolist() == [list(snap.score)] * 3


def test_arbitrary_slices_and_absences_match_one_bank(prepared: Forecast) -> None:
    sits = {10: {1: 0.14, 2: 0.48, 3: 0.3, 12: 0.05}}
    bank = draw_nfl({10: [prepared]}, runs=2 * BLOCK, seed=22, sits=sits)
    whole = bank.weeks[10]["game"]
    assert whole.drives is not None
    assert not whole.drives.flags.writeable
    assert whole.absent[2].any() and not whole.absent[2].all()
    assert not whole.stats[2][58][whole.absent[2]].any()
    for start, end in ((0, 91), (91, 273), (273, 2 * BLOCK)):
        piece = draw_nfl(
            {10: [prepared]}, runs=end - start, start=start, seed=22, sits=sits
        ).weeks[10]["game"]
        np.testing.assert_array_equal(piece.drives, whole.drives[start:end])
        for p, line in whole.stats.items():
            for stat, values in line.items():
                np.testing.assert_array_equal(
                    piece.stats[p].get(stat, 0), values[start:end]
                )
    run = BLOCK + 5
    absent = frozenset(pid for pid, out in whole.absent.items() if out[run])
    single = prepared.without(absent).draw(run, 22)
    np.testing.assert_array_equal(single.drives, whole.drives[run])
    for side in single.lines:
        for pid, stats in side.items():
            if pid:
                assert stats == Counter(
                    {k: int(v[run]) for k, v in whole.stats[pid].items()}
                )


def test_live_stats_are_counted_once_and_an_absence_preserves_plays() -> None:
    snap = matchup(State(2, -3, 18, 4, 8, 0, 1))
    snap.recorded = ({2: Counter({53: 5, 42: 55, 58: 8})}, {})
    forecast = Forecast(snap, season=2025, week=18, overtime=False)
    draws = draw_nfl({18: [forecast]}, runs=BLOCK, seed=88, sits={18: {2: 1.0}})
    game = draws.weeks[18]["game"]
    np.testing.assert_array_equal(game.stats[2][42], 55)
    assert game.stats[15][84].mean() > 0.95
    assert game.stats[15][83].mean() > 0.7
    assert game.stats[15][83].mean() < 1.0
    assert game.drives is not None and not game.drives.any()
    assert snap.state is not None
    final = Forecast(
        replace(snap, state=replace(snap.state, seconds=0)),
        season=2025,
        week=18,
    )
    updated = draws.replace_game(18, final).weeks[18]["game"]
    np.testing.assert_array_equal(updated.stats[2][42], 55)
    assert not updated.stats[15]
    assert game.stats[15][84].mean() > 0.95


def test_only_the_backs_trade_carries_and_targets() -> None:
    snap = matchup()
    home = {
        **snap.sides[0],
        4: Counter({23: 14, 24: 63, 25: 1, 58: 4, 53: 3, 42: 24}),
        6: Counter({23: 6, 24: 24, 58: 1, 53: 1, 42: 8}),
        7: Counter({23: 2, 24: 8, 58: 3, 53: 1, 42: 8}),
    }
    snap = replace(
        snap,
        sides=(home, snap.sides[1]),
        positions={**snap.positions, 6: RB, 7: RB},
    )
    f = Forecast(snap, season=2026, week=10)
    # A back can be hurt on the extra work itself.
    f.rosters[0].risk[:] = 0
    runs = range(4 * BLOCK)
    played, _ = f.draw_batch(runs, 5, {})
    sat, _ = f.without({4}).draw_batch(runs, 5, {})
    assert 4 not in sat
    for pid in (1, 2, 3):
        for stat, values in played[pid].items():
            np.testing.assert_array_equal(sat[pid][stat], values)
    for stat, listed, fraction in [(23, 2 / 3, 0.75), (58, 0.5, 0.25)]:
        gain = sat[6][stat] - played[6][stat]
        total = gain + sat[7][stat] - played[7][stat]
        assert (gain >= 0).all() and (total <= played[4][stat]).all()
        assert total.sum() / played[4][stat].sum() == pytest.approx(listed, abs=0.03)
        assert gain.sum() / total.sum() == pytest.approx(fraction, abs=0.03)


def test_the_unlisted_player_covers_the_last_back_until_he_returns() -> None:
    snap = replace(matchup(State(2100, -3, 65, 1, 10, 2, 2)), injuries={4: 0})
    f = Forecast(snap, season=2026, week=10)

    # Even an immediate return must consume a draw to keep later plays aligned.
    def after(delay: int) -> list[dict[int, Counter[int]]]:
        roster = f.rosters[0]
        i = int(np.flatnonzero(roster.ids == 4)[0])
        roster.returns[i] = (0, np.eye(4)[delay])
        return [d.lines[0] for d in f.outcomes(range(BLOCK), 42)]

    healthy, delayed, out = after(0), after(2), after(3)
    partial = False
    for full, late, gone in zip(healthy, delayed, out, strict=True):
        assert 4 not in gone
        assert totals(full) == totals(late) == totals(gone)
        for pid in (1, 2, 3):
            # Who else can score on a fumble does depend on who fumbled.
            lines = [Counter(r.get(pid)) - Counter({63: 9}) for r in (full, late, gone)]
            assert lines[0] == lines[1] == lines[2]
        for stat in (23, 58):
            before = full.get(4, Counter())[stat]
            remaining = late.get(4, Counter())[stat]
            partial |= 0 < remaining < before
            assert gone.get(0, Counter())[stat] == full.get(0, Counter())[stat] + before
    assert partial


@pytest.mark.parametrize("role", [WR, TE])
def test_missing_targets_favor_reserves_at_the_same_position(role: int) -> None:
    other = TE if role == WR else WR
    pos = np.array([QB, RB, other, role, role, role, role, 0])
    targets = np.array([0, 3, 5, 8, 6, 2, 1, 0], float)
    active = np.tile([True, True, True, False, True, True, False, True], (10000, 1))
    weight = np.zeros(active.shape)
    weight[:, 3] = 1
    draws = np.random.default_rng(42).random(len(weight))
    who = choose(weight, active, pos, targets, False, draws)
    # The established receiver, a reserve, and the unlisted replacement.
    assert set(who) == {4, 5, 7}
    np.testing.assert_allclose(
        np.bincount(who)[[4, 5, 7]] / len(who), np.array([1, 4, 4]) / 9, atol=0.02
    )


def test_turning_off_a_receiver_does_not_redraw_the_opponent(
    prepared: Forecast,
) -> None:
    played = prepared.draw(7, 3)
    out = prepared.without({2}).draw(7, 3)
    assert 2 not in out.lines[0]
    assert played.lines[1] == out.lines[1]
    assert played.drives == out.drives
    assert totals(played.lines[0])[42] == totals(out.lines[0])[42]


def test_a_club_with_no_kicker_projected_gets_an_average_one_who_is_nobody() -> None:
    def forecast(kicks: Mapping[int, float]) -> Forecast:
        snap = matchup()
        home = {**snap.sides[0], 5: Counter(cast(Any, kicks))}
        return Forecast(
            replace(snap, sides=(home, snap.sides[1])), season=2026, week=10
        )

    average, nobody = forecast(AVERAGE_KICKER), forecast({})
    kicked = 0.0
    for run in range(20):
        named, unnamed = average.draw(run, 3), nobody.draw(run, 3)
        assert named.drives == unnamed.drives
        assert totals(named.lines[0]) == totals(unnamed.lines[0])
        assert 5 not in unnamed.lines[0]
        kicked += totals(unnamed.lines[0])[84]
    assert kicked > 0


def test_invalid_down_is_rejected_before_table_lookup() -> None:
    with pytest.raises(ValueError, match="state"):
        Forecast(matchup(State(300, -3, 18, 0, 8, 0, 1)), season=2026, week=18).draw(0)


def test_no_snap_when_the_game_clock_can_expire() -> None:
    snap = matchup(State(38, 3, 60, 4, 10, 1, 0))
    snap.offense = 0
    f = Forecast(snap, season=2026, week=10, running=True, play_clock=40)
    game = draw_nfl({10: [f]}, runs=BLOCK, seed=0).weeks[10]["game"]
    assert game.drives is not None and not game.drives.any()
    assert not any(x.any() for x in game.arrays())


def test_overtime_reply_does_not_voluntarily_concede() -> None:
    from fantasy_engine.play_by_play.simulation import PUNT

    snap = matchup(State(1, 0, 70, 1, 10, 0, 0))
    snap.score = (10, 10)
    f = Forecast(snap, season=2026, week=10, running=True)
    _, snaps, _ = f.matchup.raw(1536, f.state, 0, 0)
    replies = snaps[(snaps[:, HALF] == 2) & (snaps[:, LEAD] < 0)]
    assert (replies[:, LEAD] < -3).any()
    assert not (replies[:, KIND] == PUNT).any()
    assert not ((replies[:, KIND] == FG) & (replies[:, LEAD] < -3)).any()


def test_opening_down_after_touchback_excludes_the_current_possession() -> None:
    from fantasy_engine.play_by_play.simulation import DRIVE, RETURN, TRY

    snap = matchup(State(3600, 0, 65, 1, 10, 3, 3))
    snap.score = (0, 0)
    f = Forecast(snap, season=2026, week=10)
    run, snaps = f.paths(0, 11)
    first = snaps[(run == 0) & ~np.isin(snaps[:, KIND], [TRY, RETURN])]
    drives = f.draw(0, 11).drives
    for side in (0, 1):
        assert drives[side] == len(set(first[first[:, TEAM] == side, DRIVE]) - {1})


def test_batch_requires_consecutive_runs(prepared: Forecast) -> None:
    with pytest.raises(ValueError, match="consecutive"):
        prepared.draw_batch(range(20, 10, -1), 11, {})


def points(state: State, score: tuple[int, int], **options: Any) -> list[float]:
    """Each side's mean points still to come, the side with the ball at home."""
    snap = matchup(state)
    snap.offense, snap.score = 0, score
    game = Forecast(snap, season=2026, week=10, **options)
    draws = draw_nfl({10: [game]}, runs=8 * BLOCK, seed=3).weeks[10]["game"]
    worth = {25: 6, 43: 6, 83: 3, 86: 1, 19: 2, 26: 2}
    return [
        sum(
            value * float(np.mean(draws.stats[p].get(stat, 0)))
            for p in side
            for stat, value in worth.items()
        )
        for side in snap.sides
    ]


def before_kick(seconds: int, margin: int) -> State:
    return State(seconds, margin, 15, 1, 10, 3, 3)


def test_a_try_is_drawn_and_then_the_kickoff_after_it() -> None:
    tried = points(before_kick(1500, 6), (13, 7), up_next=Next.TRY)
    kicked = points(before_kick(1500, 7), (14, 7), up_next=Next.KICKOFF)
    held = points(State(1500, 7, 70, 1, 10, 3, 3), (14, 7))
    assert 0.5 < tried[0] - kicked[0] < 1.4
    assert kicked[0] < held[0] - 0.5
    assert kicked[1] > held[1] + 0.8


def test_a_try_as_time_runs_out_ends_the_half_or_decides_the_game() -> None:
    half = points(before_kick(1800, 6), (13, 7), up_next=Next.TRY, receives_second=1)
    later = points(
        before_kick(1800, 7), (14, 7), up_next=Next.KICKOFF, receives_second=1
    )
    assert half[1] == pytest.approx(later[1], abs=0.8)
    assert points(before_kick(0, 6), (13, 7), up_next=Next.TRY) == [0, 0]
    assert points(before_kick(0, -1), (13, 14), up_next=Next.TRY)[0] > 0.9


def test_a_tie_goes_to_overtime_unless_the_game_is_over() -> None:
    tied = before_kick(0, 0)
    assert min(points(tied, (14, 14))) > 1
    assert points(tied, (14, 14), up_next=Next.NOTHING) == [0, 0]
    assert points(tied, (14, 14), overtime=False) == [0, 0]


def in_overtime(margin: int, *possessions: int, seconds: int = 300) -> State:
    """First down 25 yards out for the last of `possessions`, up by `margin`."""
    return State(0, margin, 25, 1, 10, 2, 2, Overtime(seconds, possessions))


def test_overtime_goes_on_from_who_has_had_the_ball() -> None:
    first = points(in_overtime(0, 0), (20, 20))
    later = points(in_overtime(0, 1, 0), (20, 20))
    # Only the first possession's score gives the other side a chance to answer.
    assert first[1] > later[1] + 0.3
    # Trailing by three, it plays on for the tie or the win.
    assert points(in_overtime(-3, 1, 0), (20, 23))[0] > 2
    kicked = points(in_overtime(3, 0), (23, 20), up_next=Next.KICKOFF)
    assert kicked[1] > 1


@pytest.mark.parametrize(
    ("state", "score", "up_next"),
    [
        (in_overtime(6, 1, 0), (26, 20), Next.TRY),
        (in_overtime(6, 0, seconds=0), (26, 20), Next.TRY),
        (in_overtime(3, 1, 0), (23, 20), Next.KICKOFF),
        (in_overtime(-2, 1, 0), (26, 28), Next.KICKOFF),
        (in_overtime(2, 1, 0), (22, 20), Next.DOWN),
        (in_overtime(0, 0, seconds=0), (20, 20), Next.DOWN),
    ],
    ids=[
        "touchdown",
        "touchdown as time ran out",
        "field goal",
        "answer short",
        "safety",
        "time up",
    ],
)
def test_nothing_follows_an_overtime_already_decided(
    state: State, score: tuple[int, int], up_next: Next
) -> None:
    assert points(state, score, up_next=up_next) == [0, 0]


def test_the_try_after_a_first_or_an_answering_touchdown_is_played() -> None:
    assert points(in_overtime(6, 0), (26, 20), up_next=Next.TRY)[0] > 0.9
    assert points(in_overtime(-1, 1, 0), (26, 27), up_next=Next.TRY)[0] > 0.9


@pytest.mark.parametrize("seconds", [0, 1800])
def test_an_untimed_down_is_the_last_of_its_period(seconds: int) -> None:
    from fantasy_engine.play_by_play.simulation import DRIVE, RETURN, TRY

    snap = matchup(State(seconds, -2, 20, 1, 10, 0, 0))
    snap.offense, snap.score = 0, (20, 22)
    f = Forecast(snap, season=2026, week=10, up_next=Next.UNTIMED)
    run, snaps = f.paths(0, 4)
    period = int(seconds == 0)
    after = np.isin(snaps[:, KIND], [PENALTY, RETURN, TRY])
    last = snaps[(snaps[:, HALF] == period) & ~after]
    assert len(last) == len(set(run)) == BLOCK
    assert (last[:, KIND] == FG).mean() > 0.9
    assert (last[:, DRIVE] == 1).all()
    assert (snaps[:, HALF] > period).any() == (period == 0)


def test_the_next_overtime_score_wins_with_a_kick() -> None:
    worth = points(in_overtime(0, 0, 1, 0, seconds=400), (20, 20))
    # Touchdowns would take a team past three.
    assert 2 < worth[0] < 3.1


def test_injured_players_can_return_and_a_ruling_keeps_only_earlier_work() -> None:
    snap = matchup(State(2100, -3, 65, 1, 10, 2, 2))
    home = {**snap.sides[0], 6: Counter({0: 1})}
    snap = replace(
        snap,
        sides=(home, snap.sides[1]),
        positions={**snap.positions, 6: 1},
        recorded=({2: Counter({53: 2, 42: 22, 58: 3})}, {}),
        injuries={1: 0, 2: None, 4: 1},
    )
    forecast = Forecast(snap, season=2026, week=10)
    draws = draw_nfl({10: [forecast]}, runs=4 * BLOCK, seed=42)
    game = draws.weeks[10]["game"]
    np.testing.assert_array_equal(game.stats[2][42], 22)
    np.testing.assert_array_equal(game.stats[2][58], 3)
    passes = game.stats[1][0]
    assert 0.3 < np.mean(passes > 0) < 0.6
    assert ((passes > 0) & (game.stats[6][0] > 0)).any()
    assert (game.stats[4][23] == 0).any() and (game.stats[4][23] > 0).any()
    later = Forecast(replace(snap, injuries={1: 10}), season=2026, week=10)
    stats, _ = later.draw_batch(range(BLOCK), 42, {})
    assert np.mean(stats.get(1, {}).get(0, 0)) < passes.mean() / 10
    out = forecast.without({1, 4}).draw(5, 42)
    assert 1 not in out.lines[0] and 4 not in out.lines[0]


def test_the_observed_replacement_plays_while_the_starter_is_hurt() -> None:
    snap = matchup(State(2100, -3, 65, 1, 10, 2, 2))
    home = {**snap.sides[0], 6: Counter({0: 2}), 7: Counter({0: 1})}
    snap = replace(
        snap,
        sides=(home, snap.sides[1]),
        positions={**snap.positions, 6: 1, 7: 1},
        recent_passers=((1, 7, 7), ()),
        injuries={1: 0},
    )
    forecast = Forecast(snap, season=2026, week=10)
    stats, _ = forecast.draw_batch(range(BLOCK), 42, {})
    assert stats[7][0].mean() > 5
    assert stats[1][0].mean() > 5
    assert 6 not in stats


def test_the_live_injury_fit_does_not_leak_into_earlier_seasons() -> None:
    snap = replace(
        matchup(State(2100, -3, 65, 1, 10, 2, 2)),
        injuries={1: 0, 2: 0, 4: 0},
        unannounced=frozenset({1, 2}),
    )

    def no_return(season: int) -> list[float]:
        home = Forecast(snap, season=season, week=10).rosters[0]
        return [float(chances[-1]) for _, chances in home.returns.values()]

    assert no_return(2022) == no_return(2025) == pytest.approx([0.542, 0.472, 0.472])
    assert no_return(2026) == pytest.approx([0.46131, 0.43475, 0.69])
