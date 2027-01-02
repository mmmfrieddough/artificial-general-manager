"""A lineup set on news that had not come yet reads as a safer team than it is."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np
import pytest
from fantasy_engine import Position, Starter
from fantasy_engine.managers import (
    Clock,
    Drop,
    Manager,
    Places,
    Played,
    Week,
    play_week,
)
from fantasy_engine.nfl_draws import Branch, uniform
from fantasy_engine.uncertain_week import Candidate

HOUR = 3600.0
SUNDAY = 1_000 * HOUR
NIGHT = SUNDAY + 7 * HOUR
MONDAY = SUNDAY + 31 * HOUR
NOW = SUNDAY - 2 * HOUR
WR, RB, FLEX = 4, 2, 23
RUNS = range(4_000)


def player(
    number: int,
    points: float,
    *,
    slots: Sequence[int] = (WR,),
    position: Position = Position.WR,
) -> Candidate:
    return Candidate(number, frozenset(slots), Starter(position, points), 0.0)


def play(
    rosters: Mapping[int, Sequence[Candidate]],
    clock: Clock,
    sits: Mapping[int, float],
    *,
    seats: Mapping[int, int] | None = None,
    named: frozenset[int] = frozenset(),
    branches: Sequence[Branch[Mapping[int, float]]] = (),
    out: Mapping[int, np.ndarray] | None = None,
) -> Played:
    """Everybody scores what he is projected for, or nothing where he sits."""
    absent = out or {p: uniform(f"{p}", RUNS) < chance for p, chance in sits.items()}
    everyone = [one for found in (*rosters.values(), clock.free) for one in found]
    points = {
        one.player_id: np.where(
            absent.get(one.player_id, np.zeros(len(RUNS), dtype=bool)),
            0.0,
            one.starter.projection,
        )
        for one in everyone
    }
    week = Week(clock, sits, branches)
    return play_week(
        [
            Manager(team, roster, seats or {WR: 1}, week, named=named)
            for team, roster in rosters.items()
        ],
        points,
        absent,
        runs=RUNS,
        seed=0,
        week=1,
    )


SAFE, STAR, COVER = player(1, 10), player(2, 14), player(3, 8)
KICKOFFS = {1: SUNDAY, 2: MONDAY, 3: MONDAY}


def wins(kickoff: float, *, named: frozenset[int] = frozenset()) -> int:
    """Of ten equally likely runs against 9 points, how many a team wins whose safe
    player scores 12 in three of five and 7 in two."""
    sits = np.repeat([False, True], 5)
    clock = Clock({**KICKOFFS, 2: kickoff}, NOW)
    found = play_week(
        [Manager(1, [SAFE, STAR], {WR: 1}, Week(clock, {2: 0.5}), named=named)],
        {1: np.tile([12.0, 12, 12, 7, 7], 2), 2: np.where(sits, 0.0, 14.0)},
        {2: sits},
        runs=range(10),
        seed=0,
        week=1,
    )
    return int((found.points[1] > 9).sum())


def test_a_choice_rests_only_on_news_that_has_come() -> None:
    assert wins(MONDAY) == 6
    assert wins(MONDAY, named=frozenset({2})) == 5
    assert wins(SUNDAY) == wins(SUNDAY, named=frozenset({2})) == 8


@pytest.mark.parametrize(
    ("places", "above"),
    [
        (Places(), 0.29),
        (Places(open=1, left=1), 0.67),
        (Places(drops=(Drop(9, Position.WR, 3.0),), left=1), 0.44),
    ],
    ids=["nobody", "a place to spare", "a drop that costs 3"],
)
def test_the_safe_player_starts_from_the_chance_that_makes_him_worth_it(
    places: Places, above: float
) -> None:
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: places})

    def waits(chance: float) -> bool:
        return bool(play({1: [SAFE, STAR]}, clock, {2: chance}).points[1].max() == 14)

    assert waits(above - 0.03)
    assert not waits(above + 0.03)


def test_later_news_changes_no_earlier_choice() -> None:
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: Places(open=1, left=1)})
    plays = np.zeros(len(RUNS), dtype=bool)
    roster = {1: [SAFE, STAR]}
    first, second = (
        play(roster, clock, {2: 0.8}, out={2: sits}).points[1]
        for sits in (plays, ~plays)
    )
    # The same man started on Sunday whether or not the other was to play on Monday.
    np.testing.assert_array_equal(first, second)
    assert set(first) == {10.0}


def test_cover_is_added_early_only_where_waiting_costs_more() -> None:
    cheap, dear = Drop(8, Position.WR, 0.5), Drop(9, Position.WR, 5.0)
    kickoffs = {**KICKOFFS, 8: SUNDAY, 9: MONDAY}
    roster = {1: [SAFE, STAR]}

    def added(drops: tuple[Drop, ...]) -> set[tuple[float, tuple[int, ...]]]:
        places = {1: Places(drops=drops, left=1)}
        clock = Clock(kickoffs, NOW, free=(COVER,), places=places)
        found = play(roster, clock, {2: 0.5}).pickups
        return {(one.at, one.dropped) for one in found}

    assert added((cheap, dear)) == {(SUNDAY, (8,))}
    assert added((replace(cheap, player_id=9),)) == {(MONDAY, (9,))}


def test_two_teams_cannot_add_the_same_player() -> None:
    other, next_best = player(5, 14), player(4, 6)
    kickoffs = {**KICKOFFS, 4: MONDAY, 5: MONDAY}
    places = {team: Places(open=1, left=1) for team in (1, 2)}
    clock = Clock(kickoffs, NOW, free=(COVER, next_best), places=places)
    everyone = np.ones(len(RUNS), dtype=bool)
    found = play(
        {1: [STAR], 2: [other]},
        clock,
        {2: 0.5, 5: 0.5},
        out={2: everyone, 5: everyone},
    )
    np.testing.assert_array_equal(
        found.points[1] + found.points[2], np.full(len(RUNS), 14.0)
    )
    assert found.points[1].mean() == pytest.approx(7, abs=0.1)


@pytest.mark.parametrize(
    ("clock", "covered"),
    [
        (Clock(KICKOFFS, NOW), True),
        (Clock({**KICKOFFS, 3: SUNDAY}, NOW), False),
        (Clock(KICKOFFS, NOW, clears={3: MONDAY + HOUR}), False),
        (Clock(KICKOFFS, NOW, clears={3: NIGHT}), True),
    ],
    ids=["free", "already locked", "clears too late", "clears in time"],
)
def test_only_a_player_who_can_still_be_had_covers(clock: Clock, covered: bool) -> None:
    clock = replace(clock, free=(COVER,), places={1: Places(open=1, left=1)})
    # Even at 1 in 10 nobody is added ahead of time at no gain.
    found = play({1: [STAR]}, clock, {2: 0.1})
    assert bool(found.points[1].min() == 8) is covered


@pytest.mark.parametrize(
    ("places", "dropped"),
    [
        (Places(reserve=1, left=1), ()),
        (Places(reserve=1, unreserved=frozenset({2}), left=1), None),
        (Places(open=1), None),
        (Places(open=1, room={Position.WR: 0}, left=1), None),
        (
            Places(
                open=1,
                room={Position.WR: 0},
                drops=(Drop(7, Position.RB, 0.0), Drop(8, Position.WR, 1.0)),
                left=1,
            ),
            (8,),
        ),
        (Places(open=-1, drops=(Drop(7, Position.RB, 0.0),), left=1), None),
    ],
    ids=[
        "injured reserve",
        "one it does not take",
        "no adds left",
        "position full",
        "position full but for a drop there",
        "one to leave injured reserve first",
    ],
)
def test_a_pickup_needs_a_place(
    places: Places, dropped: tuple[int, ...] | None
) -> None:
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: places})
    found = play({1: [STAR]}, clock, {2: 0.3}).pickups
    assert [one.dropped for one in found] == ([] if dropped is None else [dropped])


def test_each_place_in_injured_reserve_is_used_once() -> None:
    first, second = player(1, 14), player(2, 14, slots=(RB,), position=Position.RB)
    cover = (player(3, 8), player(4, 8, slots=(RB,), position=Position.RB))
    kickoffs = {1: SUNDAY, 2: NIGHT, 3: SUNDAY, 4: NIGHT}
    everyone = np.ones(len(RUNS), dtype=bool)

    def covered(reserve: int) -> set[float]:
        places = {1: Places(reserve=reserve, left=9)}
        found = play(
            {1: [first, second]},
            Clock(kickoffs, NOW, free=cover, places=places),
            {1: 0.3, 2: 0.3},
            seats={WR: 1, RB: 1},
            out={1: everyone, 2: everyone},
        )
        return set(found.points[1])

    assert covered(2) == {16.0}
    assert covered(1) == {8.0}


def test_moving_a_player_to_injured_reserve_makes_room_at_his_position() -> None:
    places = Places(reserve=1, left=1, room={Position.WR: 0})
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: places})
    assert play({1: [STAR]}, clock, {2: 0.3}).points[1].min() == 8


def test_the_best_cover_is_found_by_what_he_is_worth_now() -> None:
    """A backup is worth little while the man ahead of him plays, and one likely to sit
    less than he is projected for."""
    starter, missing = (
        player(1, 20, slots=(RB,), position=Position.RB),
        player(2, 14, slots=(RB,), position=Position.RB),
    )
    backup, other = (
        player(3, 5, slots=(RB,), position=Position.RB),
        player(4, 10, slots=(RB,), position=Position.RB),
    )
    clock = Clock(
        dict.fromkeys((1, 2, 3, 4), SUNDAY),
        NOW,
        free=(backup, other),
        places={1: Places(open=1, left=1)},
    )
    branches = [Branch(frozenset(), frozenset({1}), {3: 15.0})]
    never, always = (np.full(len(RUNS), one) for one in (False, True))

    def added(sits: Mapping[int, float], out: Mapping[int, np.ndarray]) -> set[int]:
        found = play(
            {1: [starter, missing]},
            clock,
            sits,
            seats={RB: 2},
            branches=branches,
            out=out,
        )
        return {one.player_id for one in found.pickups}

    assert added({1: 0.3, 2: 0.3}, {1: never, 2: always}) == {4}
    assert added({1: 0.3, 2: 0.3}, {1: always, 2: never}) == {3}

    doubtful = replace(
        clock, kickoffs={**KICKOFFS, 4: MONDAY}, free=(player(3, 12), player(4, 11))
    )
    early = replace(
        doubtful, places={1: Places(drops=(Drop(9, Position.WR, 0.0),), left=1)}
    )
    early = replace(early, kickoffs={**early.kickoffs, 9: SUNDAY})
    found = play({1: [STAR]}, early, {2: 0.5, 3: 0.45})
    assert {one.player_id for one in found.pickups if one.at == SUNDAY} == {4}


def test_one_ruled_out_is_nobody_s_later_cover() -> None:
    hurt = player(3, 12)
    clock = Clock(KICKOFFS, NOW)
    found = play({1: [SAFE, STAR, hurt]}, clock, {2: 0.5, 3: 1.0})
    assert set(found.points[1]) == {10.0}


def test_players_locked_in_take_a_seat_each() -> None:
    named = replace(player(1, 13, slots=(RB, FLEX), position=Position.RB), locked=True)
    seated = replace(player(2, 7, slots=(RB,), position=Position.RB), locked=True)
    open_ = player(3, 9, slots=(RB, FLEX), position=Position.RB)
    clock = Clock({3: SUNDAY}, NOW)
    for roster in ([named, seated, open_], [seated, named, open_]):
        found = play({1: roster}, clock, {}, seats={RB: 1, FLEX: 1})
        assert set(found.points[1]) == {20.0}


def test_nobody_adds_a_second_man_in_case_the_first_sits() -> None:
    """Each is a little more likely to play once his inactive list is out."""
    both = (player(3, 16), player(4, 16))
    clock = Clock(
        {3: MONDAY, 4: SUNDAY},
        NOW,
        free=both,
        places={1: Places(open=5, left=5)},
    )
    found = play({1: []}, clock, {3: 0.02, 4: 0.02})
    assert sum(len(one.runs) for one in found.pickups) < 1.05 * len(RUNS)


def test_a_late_quarterback_scratch() -> None:
    star, spare = (
        player(2, 20, slots=(0,), position=Position.QB),
        player(3, 15, slots=(0,), position=Position.QB),
    )
    everyone = np.ones(len(RUNS), dtype=bool)

    def score(kickoff: float, free: tuple[Candidate, ...]) -> set[float]:
        places = {1: Places(open=1, left=1)}
        clock = Clock({2: MONDAY, 3: kickoff}, NOW, free=free, places=places)
        # A chance too small to have planned for.
        found = play({1: [star]}, clock, {2: 0.02}, seats={0: 1}, out={2: everyone})
        return set(found.points[1])

    assert score(MONDAY, ()) == {0.0}
    assert score(MONDAY, (spare,)) == {15.0}
    assert score(SUNDAY, (spare,)) == {0.0}


def test_a_better_free_agent_is_no_reason_to_add_him_with_everybody_healthy() -> None:
    better = player(3, 20)
    clock = Clock(KICKOFFS, NOW, free=(better,), places={1: Places(open=1, left=1)})
    assert not play({1: [SAFE, STAR]}, clock, {}).pickups


def test_one_ruled_out_or_a_seat_nobody_fills_is_covered() -> None:
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: Places(open=1, left=1)})
    assert set(play({1: []}, clock, {}).points[1]) == {8.0}
    # A fill-in is upgraded only because the man he stands in for was worth more.
    low, out = player(1, 2), player(2, 0)
    assert not play({1: [low, out]}, clock, {2: 1.0}).pickups
    missed = replace(clock, healthy={2: 14.0})
    assert set(play({1: [low, out]}, missed, {2: 1.0}).points[1]) == {8.0}


def test_a_late_player_keeps_the_flex_open() -> None:
    """Two starters of equal worth: the one who may be replaced from either position is
    kept for the seat that either fits."""
    early = player(1, 12, slots=(WR, FLEX))
    late = player(2, 12, slots=(WR, FLEX))
    back = player(3, 9, slots=(RB, FLEX), position=Position.RB)
    clock = Clock({1: SUNDAY, 2: MONDAY, 3: MONDAY}, NOW)
    found = play({1: [early, late, back]}, clock, {2: 0.3}, seats={WR: 1, FLEX: 1})
    assert set(found.points[1]) == {24.0, 21.0}


def test_a_league_that_locks_everyone_at_once_sets_one_lineup() -> None:
    clock = Clock(KICKOFFS, NOW, deadline=SUNDAY)
    assert set(play({1: [SAFE, STAR]}, clock, {2: 0.5}).points[1]) == {10.0}
    assert set(play({1: [SAFE, STAR]}, clock, {2: 0.2}).points[1]) == {0.0, 14.0}


def test_a_report_out_before_the_lock_is_news_and_the_inactive_list_is_not() -> None:
    sits = {2: 0.5}
    roster = {1: [SAFE, STAR]}
    found = play(roster, Clock(KICKOFFS, SUNDAY - 24 * HOUR), sits).points[1]
    # Some are ruled out by Saturday's report and replaced. The rest are not, which
    # makes playing likely enough to wait.
    assert 0.3 < (found == 10).mean() < 0.42
    assert 0.1 < (found == 0).mean() < 0.17
    after = play(roster, Clock(KICKOFFS, NOW), sits).points[1]
    assert set(after) == {10.0}


def test_a_teammates_line_does_not_give_a_scratch_away() -> None:
    """The backup is worth starting only where the man ahead of him sits, which is not
    known when the safe player locks."""
    backup = player(2, 1)
    branches = [Branch(frozenset(), frozenset({9}), {2: 16.0})]
    kickoffs = {**KICKOFFS, 9: MONDAY}
    found = play({1: [SAFE, backup]}, Clock(kickoffs, NOW), {9: 0.5}, branches=branches)
    assert set(found.points[1]) == {10.0}


def test_a_line_that_turns_on_a_teammate_counts_his_chance_to_play() -> None:
    """Somebody all but certain to sit was planned on as if he played, which made his
    backup look worthless and a free agent on his club better than he is."""
    lead = {9: 0.98}
    kickoffs = {**KICKOFFS, 9: MONDAY}
    backup = player(2, 14)
    plays = [Branch(frozenset({9}), frozenset(), {2: 1.0})]
    found = play({1: [SAFE, backup]}, Clock(kickoffs, NOW), lead, branches=plays)
    # He waits for the backup, who is worth 14 but for one time in fifty.
    assert (found.points[1] == 14).mean() > 0.9

    better = [Branch(frozenset({9}), frozenset(), {3: 20.0})]
    place = {1: Places(open=1, left=1)}
    clock = Clock(kickoffs, NOW, free=(player(3, 9),), places=place)
    own = player(2, 9.4)
    assert not play({1: [own]}, clock, lead, branches=better).pickups

    # At even odds he is worth the average of his two lines.
    even = [Branch(frozenset({9}), frozenset(), {2: 4.0})]
    clock = Clock(kickoffs, NOW)
    for safe, waits in ((8.0, True), (10.0, False)):
        roster = [player(1, safe), backup]
        found = play({1: roster}, clock, {9: 0.5}, branches=even)
        assert bool((found.points[1] == 14).any()) is waits


def test_any_real_gain_is_taken() -> None:
    kickoffs = {**KICKOFFS, 1: MONDAY}
    clock = Clock(kickoffs, NOW, free=(COVER,), places={1: Places(open=1, left=1)})
    fill_in = player(1, 7.9)
    everyone = np.ones(len(RUNS), dtype=bool)
    roster = {1: [fill_in, STAR]}
    found = play(roster, clock, {2: 0.3}, out={2: everyone})
    assert {one.player_id for one in found.pickups} == {3}


def test_cover_can_be_better_than_the_man_he_stands_in_for() -> None:
    """A free agent worth more than the missing starter is the best cover, not an upgrade
    to leave for later."""
    missing, fill_in = player(2, 8), player(1, 7)
    kickoffs = {**KICKOFFS, 1: MONDAY, 4: MONDAY}
    free = (player(3, 10.5), player(4, 8.5))
    clock = Clock(kickoffs, NOW, free=free, places={1: Places(open=1, left=1)})
    everyone = np.ones(len(RUNS), dtype=bool)
    found = play({1: [missing, fill_in]}, clock, {2: 0.3}, out={2: everyone})
    assert {one.player_id for one in found.pickups} == {3}


def test_somebody_missing_is_no_reason_to_upgrade_another_seat() -> None:
    kicker, better = (
        player(5, 9, slots=(17,), position=Position.K),
        player(6, 11, slots=(17,), position=Position.K),
    )
    kickoffs = {**KICKOFFS, 5: MONDAY, 6: MONDAY}
    clock = Clock(
        kickoffs, NOW, free=(COVER, better), places={1: Places(open=5, left=5)}
    )
    everyone = np.ones(len(RUNS), dtype=bool)
    found = play(
        {1: [STAR, kicker]}, clock, {2: 0.3}, seats={WR: 1, 17: 1}, out={2: everyone}
    )
    assert {one.player_id for one in found.pickups} == {3}


def test_one_of_two_alike_is_enough() -> None:
    """Their lines turn on teammates, so which is worth more changes with the news."""
    both = (player(3, 9), player(4, 8.9))
    kickoffs = {3: MONDAY, 4: MONDAY, 8: MONDAY, 9: MONDAY}
    lines = [
        Branch(frozenset({8}), frozenset(), {3: 9.6}),
        Branch(frozenset({9}), frozenset(), {4: 9.5}),
    ]
    clock = Clock(kickoffs, NOW, free=both, places={1: Places(open=5, left=5)})
    found = play({1: []}, clock, {8: 0.5, 9: 0.6}, branches=lines)
    assert sum(len(one.runs) for one in found.pickups) == len(RUNS)


def picked(
    roster: Sequence[Candidate],
    free: Sequence[Candidate],
    sits: Mapping[int, float],
    *,
    at: Mapping[int, float],
    out: Sequence[int] = (),
    now: float = NOW,
    places: Places | None = None,
    seats: Mapping[int, int] | None = None,
    branches: Sequence[Branch[Mapping[int, float]]] = (),
) -> set[tuple[int, tuple[int, ...]]]:
    """Who a team adds, and for whom, where just the players in `out` sit."""
    kickoffs = {
        **dict.fromkeys([one.player_id for one in (*roster, *free)], MONDAY),
        **dict.fromkeys(sits, MONDAY),
        **at,
    }
    clock = Clock(
        kickoffs, now, free=tuple(free), places={1: places or Places(open=1, left=1)}
    )
    absent = {p: np.full(len(RUNS), p in out) for p in sits}
    found = play({1: roster}, clock, sits, seats=seats, branches=branches, out=absent)
    return {(one.player_id, one.dropped) for one in found.pickups}


LEAD = 9
"""On no roster, and his absence is what makes a backup worth starting."""


def kicker(number: int, points: float) -> Candidate:
    return player(number, points, slots=(17,), position=Position.K)


def back(number: int, points: float) -> Candidate:
    return player(number, points, slots=(RB,), position=Position.RB)


def test_a_backup_is_not_given_up_while_the_man_ahead_of_him_may_sit() -> None:
    drops = (Drop(2, Position.RB, 0.0), Drop(7, Position.WR, 1.0))
    found = picked(
        [kicker(5, 9), back(2, 1)],
        [kicker(4, 4)],
        {5: 1.0, LEAD: 0.5},
        at={},
        out=[5, LEAD],
        places=Places(drops=drops, left=1),
        seats={17: 1, RB: 1},
        branches=[Branch(frozenset(), frozenset({LEAD}), {2: 16.0})],
    )
    # Nobody knew what the kicker was projected for, so his seat counts as empty.
    assert found <= {(4, (7,))}


@pytest.mark.parametrize("lead", [0.0, 0.5, 0.95])
@pytest.mark.parametrize("other", [(), (back(6, 10),)], ids=["alone", "a choice"])
def test_a_teammate_s_doubt_does_not_hide_a_missing_starter(
    lead: float, other: tuple[Candidate, ...]
) -> None:
    found = picked(
        [kicker(5, 5), back(2, 1), *other],
        [kicker(4, 4)],
        {5: 0.03, LEAD: lead},
        at={5: SUNDAY, 4: SUNDAY},
        out=[5],
        seats={17: 1, RB: 1},
        branches=[Branch(frozenset(), frozenset({LEAD}), {2: 16.0})],
    )
    assert found == {(4, ())}


def test_a_teammate_s_doubt_is_nobody_missing() -> None:
    found = picked(
        [back(1, 10), player(2, 14)],
        [player(3, 12)],
        {LEAD: 0.5},
        at={1: SUNDAY},
        seats={WR: 1, RB: 1},
        branches=[Branch(frozenset(), frozenset({LEAD}), {2: 8.0})],
    )
    assert not found


def test_a_small_doubt_is_no_reason_to_upgrade_early() -> None:
    def added(out: Sequence[int]) -> set[tuple[int, tuple[int, ...]]]:
        return picked(
            [back(1, 10), STAR],
            [player(3, 14.5)],
            {2: 0.1},
            at={1: SUNDAY},
            out=out,
            seats={WR: 1, RB: 1},
        )

    assert not added([])
    assert added([2]) == {(3, ())}


@pytest.mark.parametrize("now", [NOW, SUNDAY - 24 * HOUR])
def test_news_of_a_free_agent_s_teammate_counts(now: float) -> None:
    def added(out: Sequence[int]) -> set[int]:
        found = picked(
            [STAR],
            [player(3, 1), player(4, 6)],
            {2: 0.3, LEAD: 0.2},
            at={},
            out=[2, *out],
            now=now,
            branches=[Branch(frozenset(), frozenset({LEAD}), {3: 16.0})],
        )
        return {one for one, _ in found}

    assert added([LEAD]) == {3}
    assert added([]) == {4}


def test_a_bench_player_s_absence_still_counts_for_his_backup() -> None:
    clock = Clock({1: SUNDAY, 2: SUNDAY + 1200, 9: SUNDAY + 1200}, NOW)
    everyone = np.ones(len(RUNS), dtype=bool)
    found = play(
        {1: [back(1, 10), back(2, 3), back(9, 9)]},
        clock,
        {9: 0.05},
        seats={RB: 1},
        branches=[Branch(frozenset(), frozenset({9}), {2: 15.0})],
        out={9: everyone},
    )
    # He is scored on the figure he started with.
    assert set(found.points[1]) == {3.0}


def test_the_next_man_is_offered_where_the_best_has_no_room() -> None:
    wide, runner = (
        player(3, 9, slots=(FLEX,)),
        player(4, 8, slots=(FLEX,), position=Position.RB),
    )
    missing = player(2, 14, slots=(FLEX,), position=Position.RB)
    places = Places(open=1, room={Position.WR: 0}, left=1)
    found = picked(
        [missing],
        [wide, runner],
        {2: 0.3},
        at={},
        out=[2],
        places=places,
        seats={FLEX: 1},
    )
    assert found == {(4, ())}


def test_a_position_with_a_free_place_is_weighed_beside_one_that_needs_a_drop() -> None:
    def flex(number: int, points: float, position: Position) -> Candidate:
        return player(number, points, slots=(FLEX,), position=position)

    places = Places(
        open=1,
        left=1,
        room={Position.WR: 0},
        drops=(Drop(7, Position.WR, 10.0),),
    )
    found = picked(
        [flex(2, 14, Position.RB)],
        [flex(3, 9, Position.WR), flex(4, 8, Position.RB)],
        {2: 0.3},
        at={},
        out=[2],
        places=places,
        seats={FLEX: 1},
    )
    assert found == {(4, ())}


@pytest.mark.parametrize(("chance", "added"), [(0.3, False), (0.5, True), (0.85, True)])
def test_cover_that_locks_before_the_news_is_added_first(
    chance: float, added: bool
) -> None:
    clock = Clock(
        {**KICKOFFS, 3: SUNDAY},
        NOW,
        free=(COVER,),
        places={1: Places(open=1, left=1)},
    )
    found = play({1: [STAR]}, clock, {2: chance})
    assert set(found.points[1]) == ({8.0} if added else {0.0, 14.0})


def test_dropping_somebody_in_doubt_is_no_reason_to_upgrade_another_seat() -> None:
    found = picked(
        [kicker(5, 8), STAR, player(6, 12)],
        [kicker(3, 9)],
        {2: 0.7, 6: 0.95},
        at={3: SUNDAY, 5: SUNDAY},
        places=Places(drops=(Drop(6, Position.WR, 0.0),), left=1),
        seats={WR: 2, 17: 1},
    )
    assert not found


@pytest.mark.parametrize("chance", [1.0, 0.2])
def test_news_outlasts_the_kickoff_it_came_before(chance: float) -> None:
    found = picked(
        [back(1, 10), STAR],
        [player(3, 1), player(4, 6)],
        {2: 0.2, LEAD: chance},
        at={1: SUNDAY},
        out=[2, LEAD],
        seats={WR: 1, RB: 1},
        branches=[Branch(frozenset(), frozenset({LEAD}), {3: 16.0})],
    )
    assert found == {(3, ())}


def test_an_absence_known_a_kickoff_early_is_not_forgotten() -> None:
    soon = SUNDAY + 1200
    found = picked(
        [back(1, 10), player(2, 15)],
        [player(3, 14), player(4, 10)],
        {2: 0.2, LEAD: 0.2},
        at={1: SUNDAY, 2: soon, 3: soon, 4: soon, LEAD: soon},
        out=[2, LEAD],
        places=Places(open=5, left=5),
        seats={WR: 1, RB: 1},
        branches=[Branch(frozenset(), frozenset({LEAD}), {3: 4.0})],
    )
    assert found == {(4, ())}


def test_news_of_a_man_already_added_is_planned_on() -> None:
    soon, saturday = SUNDAY + 1200, SUNDAY - 20 * HOUR
    everyone = np.ones(len(RUNS), dtype=bool)

    def start(
        now: float,
        star: float,
        cover: float,
        doubt: int,
        branches: Sequence[Branch[Mapping[int, float]]] = (),
    ) -> Played:
        clock = Clock(
            {1: SUNDAY, 2: star, 3: soon, LEAD: soon},
            now,
            free=(player(3, cover),),
            places={1: Places(open=1, left=1)},
        )
        return play(
            {1: [SAFE, STAR]},
            clock,
            {2: 0.2, doubt: 0.2},
            branches=branches,
            out={2: everyone, doubt: everyone},
        )

    ruled_out = start(saturday - HOUR, saturday, 16, 3)
    assert set(ruled_out.points[1]) == {10.0}
    in_for_the_lead = [Branch(frozenset(), frozenset({LEAD}), {3: 16.0})]
    better = start(NOW, soon, 1, LEAD, in_for_the_lead)
    # He is scored on his usual figure, so this is him starting.
    assert set(better.points[1]) == {1.0}


def test_an_empty_seat_is_worth_what_its_best_free_agent_is_now() -> None:
    found = picked(
        [],
        [player(3, 0)],
        {LEAD: 1.0},
        at={},
        out=[LEAD],
        branches=[Branch(frozenset(), frozenset({LEAD}), {3: 15.0})],
    )
    assert found == {(3, ())}


def test_looking_past_a_report_allows_for_what_it_will_say() -> None:
    """The line that is all but sure is not marked down because somebody will have said
    so by then."""
    saturday = SUNDAY - 20 * HOUR
    clock = Clock({1: saturday, 2: MONDAY, 5: SUNDAY, LEAD: MONDAY}, saturday - HOUR)
    found = play(
        {1: [player(1, 12.5), player(2, 14), back(5, 5)]},
        clock,
        {LEAD: 0.95},
        seats={WR: 1, RB: 1},
        branches=[Branch(frozenset({LEAD}), frozenset(), {2: 1.0})],
    )
    assert (found.points[1] == 19).mean() > 0.9


def test_a_report_on_a_man_already_added_is_heard() -> None:
    thursday = SUNDAY - 65 * HOUR
    everyone = np.ones(len(RUNS), dtype=bool)
    clock = Clock(
        {2: thursday, 3: MONDAY, 4: SUNDAY},
        thursday - HOUR,
        free=(player(3, 16), player(4, 8)),
        places={1: Places(open=2, left=2)},
    )
    found = play({1: [STAR]}, clock, {2: 0.95, 3: 0.3}, out={2: everyone, 3: everyone})
    # He is replaced on Sunday where the report ruled him out, which it mostly does.
    assert 0.7 < (found.points[1] == 8).mean() < 1


@pytest.mark.parametrize(("chance", "early"), [(0.03, False), (0.3, True)])
def test_a_healthy_player_s_absence_waits_for_the_inactive_list(
    chance: float, early: bool
) -> None:
    saturday = SUNDAY - 20 * HOUR
    clock = Clock(
        {1: saturday, 2: SUNDAY, 3: SUNDAY},
        SUNDAY - 72 * HOUR,
        free=(COVER,),
        places={1: Places(open=1, left=1)},
    )
    everyone = np.ones(len(RUNS), dtype=bool)
    found = play(
        {1: [back(1, 10), STAR]},
        clock,
        {2: chance},
        seats={WR: 1, RB: 1},
        out={2: everyone},
    )
    added = {one.at for one in found.pickups}
    assert added == ({saturday, SUNDAY} if early else {SUNDAY})


def test_runs_come_out_the_same_however_they_are_cut() -> None:
    clock = Clock(KICKOFFS, NOW, free=(COVER,), places={1: Places(open=1, left=1)})
    week = Week(clock, {2: 0.4, 3: 0.05})
    out = {p: uniform(f"{p}", RUNS) < chance for p, chance in week.sits.items()}
    points = {
        one.player_id: np.where(
            out.get(one.player_id, False), 0.0, one.starter.projection
        )
        * np.ones(len(RUNS))
        for one in (SAFE, STAR, COVER)
    }
    team = Manager(1, [SAFE, STAR], {WR: 1}, week)
    whole = play_week([team], points, out, runs=RUNS, seed=0, week=1).points[1]
    later = slice(1_000, None)
    part = play_week(
        [team],
        {p: values[later] for p, values in points.items()},
        {p: values[later] for p, values in out.items()},
        runs=RUNS[later],
        seed=0,
        week=1,
    )
    np.testing.assert_array_equal(whole[later], part.points[1])
