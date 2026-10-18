"""A pool cut short for speed answers with a lineup that still reads as the
best, and a fallback named for the wrong seat reads like the right one.

Neither shows anywhere downstream: the owner is told to roster the wrong
player, or claims the wrong one behind him, and every figure beside the
advice looks measured.
"""

import random
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import LineupCandidate, PlayerGame, optimize_current_lineup
from fantasy_engine.week_targets import (
    WeekTargets,
    find_week_targets,
    prune_available,
)

EASTERN = ZoneInfo("America/New_York")
THURSDAY = datetime(2026, 9, 10, 20, 15, tzinfo=EASTERN)
SUNDAY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
SUNDAY_LATE = datetime(2026, 9, 13, 16, 25, tzinfo=EASTERN)
MONDAY = datetime(2026, 9, 14, 20, 15, tzinfo=EASTERN)
FRIDAY = datetime(2026, 9, 11, 12, 0, tzinfo=EASTERN)
"""After the Thursday game and before the Sunday ones."""

QB_SLOT, RB_SLOT, WR_SLOT, TE_SLOT, FLEX, BENCH = 0, 2, 4, 6, 23, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 2, WR_SLOT: 2, TE_SLOT: 1, FLEX: 1}
SMALL = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}

QB_SLOTS = frozenset({QB_SLOT, BENCH})
RB_SLOTS = frozenset({RB_SLOT, FLEX, BENCH})
WR_SLOTS = frozenset({WR_SLOT, FLEX, BENCH})
TE_SLOTS = frozenset({TE_SLOT, FLEX, BENCH})
DUAL_SLOTS = frozenset({RB_SLOT, WR_SLOT, FLEX, BENCH})
"""A player ESPN lists at both runner and receiver."""


def candidate(
    player_id: int,
    eligible: frozenset[int],
    slot: int,
    projection: float | None,
    kickoff: datetime = SUNDAY,
    *,
    game: bool = True,
    ruled_out: bool = False,
) -> LineupCandidate:
    return LineupCandidate(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=kickoff) if game else None,
        projection=projection,
        ruled_out=ruled_out,
    )


def lineup_of(found: WeekTargets) -> dict[int, float | None]:
    return {seat.player_id: seat.projection for seat in found.lineup}


def solve(
    roster: list[LineupCandidate],
    available: list[LineupCandidate],
    slots: dict[int, int] = STARTING,
    plays: dict[int, bool] | None = None,
) -> WeekTargets:
    return find_week_targets(
        roster, available, plays=plays or {}, starting_slots=slots, now=FRIDAY
    )


def fallbacks_of(found: WeekTargets, player_id: int) -> list[int]:
    target = next(target for target in found.targets if target.player_id == player_id)
    return [fallback.player_id for fallback in target.fallbacks]


def started(players: list[LineupCandidate], slots: dict[int, int]) -> set[int]:
    return {
        placement.player_id
        for placement in optimize_current_lineup(
            players, starting_slots=slots, now=FRIDAY
        ).placements
    }


def test_cutting_the_pool_leaves_the_best_lineup_where_it_was() -> None:
    # The flex takes runners, receivers and tight ends, and the dual-eligible
    # players form a group of their own that both receiver and runner seats
    # draw on, so a cut counting seats per position would drop one the best
    # lineup starts.
    roster = [
        candidate(1, QB_SLOTS, QB_SLOT, 18.0, THURSDAY),
        candidate(2, RB_SLOTS, RB_SLOT, 9.0),
        candidate(3, WR_SLOTS, WR_SLOT, 7.0),
        candidate(4, TE_SLOTS, TE_SLOT, 5.0),
        candidate(5, WR_SLOTS, BENCH, 3.0),
    ]
    rng = random.Random(20261017)
    for _ in range(25):
        figures = rng.sample(range(1, 2000), 40)
        pool = [
            candidate(
                100 + index,
                rng.choice([QB_SLOTS, RB_SLOTS, WR_SLOTS, TE_SLOTS, DUAL_SLOTS]),
                BENCH,
                figure / 100,
                rng.choice([SUNDAY, MONDAY]),
            )
            for index, figure in enumerate(figures)
        ]
        cut = prune_available(pool, starting_slots=STARTING)
        whole = optimize_current_lineup(
            [*roster, *pool], starting_slots=STARTING, now=FRIDAY
        )
        kept = optimize_current_lineup(
            [*roster, *cut], starting_slots=STARTING, now=FRIDAY
        )

        assert len(cut) < len(pool)
        assert kept.total_points == whole.total_points
        assert started([*roster, *cut], STARTING) == started([*roster, *pool], STARTING)


def test_a_target_held_out_makes_room_for_the_next_player_the_cut_left_out() -> None:
    # Three runner seats, counting the flex, so the fourth runner is cut from
    # the first solve. Cut once and reused, the pool would lose him for good
    # and the first runner's seat would read as going empty.
    roster = [
        candidate(1, QB_SLOTS, QB_SLOT, 18.0),
        candidate(2, WR_SLOTS, WR_SLOT, 14.0),
        candidate(3, WR_SLOTS, WR_SLOT, 12.0),
        candidate(4, TE_SLOTS, TE_SLOT, 8.0),
    ]
    available = [
        candidate(11, RB_SLOTS, BENCH, 30.0),
        candidate(12, RB_SLOTS, BENCH, 20.0),
        candidate(13, RB_SLOTS, BENCH, 10.0),
        candidate(14, RB_SLOTS, BENCH, 6.0),
        candidate(15, RB_SLOTS, BENCH, 4.0),
    ]

    found = solve(roster, available)
    first = found.targets[0]

    assert first.player_id == 11
    assert first.adds == pytest.approx(30.0 - 6.0)
    # Without the first three runners nobody is left for the third seat.
    assert fallbacks_of(found, 11) == [14, 15]


ROSTER = [
    candidate(1, QB_SLOTS, QB_SLOT, 18.0),
    candidate(2, RB_SLOTS, RB_SLOT, 15.0),
    candidate(3, RB_SLOTS, RB_SLOT, 12.0),
    candidate(4, RB_SLOTS, FLEX, 11.0),
    candidate(5, WR_SLOTS, WR_SLOT, 14.0),
    candidate(6, WR_SLOTS, WR_SLOT, 9.0),
    candidate(7, WR_SLOTS, BENCH, 9.0),
    candidate(8, TE_SLOTS, TE_SLOT, 8.0),
    candidate(9, RB_SLOTS, BENCH, 4.0),
]


def test_a_target_s_fallbacks_end_at_the_player_the_roster_already_holds() -> None:
    found = solve(ROSTER, [candidate(20, RB_SLOTS, BENCH, 16.0)])
    (target,) = found.targets
    assert found.total_points is not None

    assert target.player_id == 20
    # Without him the flex runner the roster holds takes the seat back.
    assert target.adds == pytest.approx(16.0 - 11.0)
    (fallback,) = target.fallbacks
    assert fallback.player_id == 4
    assert fallback.total_points == pytest.approx(found.total_points - 5.0)
    assert found.roster_only_points == pytest.approx(found.total_points - 5.0)


def test_targets_come_most_valuable_first() -> None:
    found = solve(
        ROSTER,
        [candidate(20, RB_SLOTS, BENCH, 13.0), candidate(21, WR_SLOTS, BENCH, 20.0)],
    )

    assert [target.player_id for target in found.targets] == [21, 20]


def test_where_equals_trade_places_the_fallback_is_who_the_seat_goes_to() -> None:
    # Without the receiver the solve also trades one nine-point player for
    # another, a tie his absence settles the other way, so two players
    # enter. The one in his seat is the one whose figure leaves the margin.
    roster = [
        candidate(2, RB_SLOTS, RB_SLOT, 9.0),
        candidate(3, RB_SLOTS, BENCH, 9.0, MONDAY),
        candidate(4, WR_SLOTS, BENCH, 6.0, MONDAY),
        candidate(5, TE_SLOTS, BENCH, 9.0, SUNDAY_LATE),
    ]

    found = solve(roster, [candidate(1, DUAL_SLOTS, BENCH, 12.0, SUNDAY_LATE)], SMALL)

    assert found.targets[0].adds == pytest.approx(12.0 - 6.0)
    assert fallbacks_of(found, 1) == [4]


def test_a_seat_that_would_go_empty_has_no_fallback() -> None:
    # Nobody else plays receiver. His absence also settles a tie between
    # nine-point players the other way, which is no fallback for his seat.
    roster = [
        candidate(1, QB_SLOTS, BENCH, 18.0),
        candidate(3, TE_SLOTS, BENCH, 9.0, SUNDAY_LATE),
        candidate(4, RB_SLOTS, BENCH, 9.0),
        candidate(5, RB_SLOTS, BENCH, 9.0, MONDAY),
    ]

    found = solve(roster, [candidate(2, WR_SLOTS, BENCH, 12.0)], SMALL)

    assert found.targets[0].adds == pytest.approx(12.0)
    assert fallbacks_of(found, 2) == []


def test_of_equals_entering_together_the_fallback_is_one_who_fits_his_seat() -> None:
    roster = [
        candidate(1, QB_SLOTS, BENCH, 18.0, MONDAY),
        candidate(2, TE_SLOTS, BENCH, 6.0, SUNDAY_LATE),
        candidate(3, RB_SLOTS, BENCH, 6.0, MONDAY),
        candidate(5, WR_SLOTS, BENCH, 6.0),
        candidate(6, RB_SLOTS, BENCH, 6.0),
    ]

    found = solve(roster, [candidate(4, DUAL_SLOTS, BENCH, 12.0)], SMALL)

    assert fallbacks_of(found, 4) == [5]


def test_a_seat_already_locked_is_marked_and_never_a_target() -> None:
    roster = [candidate(1, QB_SLOTS, QB_SLOT, 18.0, THURSDAY), *ROSTER[1:]]

    found = solve(roster, [candidate(20, QB_SLOTS, BENCH, 30.0)])
    seat = next(seat for seat in found.lineup if seat.player_id == 1)

    assert seat.locked
    assert found.targets == ()


def test_a_player_nobody_holds_counts_only_if_he_can_still_start_on_a_figure() -> None:
    # Kept for their projections, the two receivers whose game has kicked
    # off would fill the places the cut leaves receivers, and the one who
    # can still be added would never reach the search.
    roster = [
        candidate(1, QB_SLOTS, QB_SLOT, 18.0),
        candidate(2, RB_SLOTS, RB_SLOT, 15.0),
        candidate(3, WR_SLOTS, WR_SLOT, 12.0),
    ]
    available = [
        candidate(21, WR_SLOTS, BENCH, 30.0, THURSDAY),
        candidate(22, WR_SLOTS, BENCH, 25.0, THURSDAY),
        candidate(23, WR_SLOTS, BENCH, 10.0),
        candidate(24, RB_SLOTS, BENCH, None),
    ]

    assert set(lineup_of(solve(roster, available, SMALL))) == {1, 2, 3, 23}


def test_a_player_likely_to_play_counts_whatever_espn_tags_him() -> None:
    # ESPN still tags him out from last week.
    roster = [*ROSTER[:1], candidate(2, RB_SLOTS, RB_SLOT, 15.0, ruled_out=True)]
    roster += ROSTER[2:]

    assert 2 not in lineup_of(solve(roster, []))
    assert 2 in lineup_of(solve(roster, [], plays={2: True}))


def test_a_player_likely_to_sit_is_held_out_and_said_to_start_if_he_plays() -> None:
    found = solve(ROSTER, [], plays={2: False, 9: False})

    assert 2 not in lineup_of(found)
    # The bench runner would not start either way, so he is not reported.
    assert found.would_start == (2,)


def test_each_player_held_out_is_reported_if_he_alone_would_start() -> None:
    # Back together, the better quarterback bumps the other; back alone,
    # either would start over the one the roster plays.
    roster = [
        candidate(1, QB_SLOTS, QB_SLOT, 10.0),
        candidate(2, QB_SLOTS, BENCH, 18.0),
        candidate(3, QB_SLOTS, BENCH, 16.0),
        candidate(4, RB_SLOTS, RB_SLOT, 9.0),
    ]

    found = solve(roster, [], SMALL, plays={2: False, 3: False})

    assert found.would_start == (2, 3)
