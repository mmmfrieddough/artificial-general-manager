"""Claims built so that a need lands one player at most and a pickup always
finds a drop.

A fallback filed where it can win beside its first choice, or two claims
counting on one drop, read as an ordinary list, and ESPN settles them without a
word about either.
"""

from collections.abc import Sequence

import pytest
from fantasy_engine import Position
from fantasy_engine.claims import (
    BenchPickup,
    ClaimLine,
    LeftOut,
    LineupNeed,
    PositionLimits,
    Step,
    plan_claims,
)

KEEPER, SPARE, BACKUP, INJURED = 1, 2, 3, 4
STAR, RUNNER_UP, DEPTH, LONG_SHOT = 11, 12, 13, 14

TE = LineupNeed(name="TE", targets=(STAR, RUNNER_UP, DEPTH))
RB = LineupNeed(name="RB", targets=(LONG_SHOT,))
WIDE, DEEP = 21, 22
BENCH_WIDE = BenchPickup(name="bench wide", target=WIDE)
BENCH_DEEP = BenchPickup(name="bench deep", target=DEEP)
DROPS = (KEEPER, SPARE, BACKUP, INJURED)


def pairs(lines: Sequence[ClaimLine]) -> list[tuple[int, int | None]]:
    return [(line.add, line.drop) for line in lines]


def test_needs_take_the_least_valuable_drops_and_pickups_roll_behind_them() -> None:
    planned = plan_claims([TE, RB], [BENCH_WIDE, BENCH_DEEP], drops=DROPS, cap=20)

    assert pairs(planned.lines) == [
        (STAR, KEEPER),
        (RUNNER_UP, KEEPER),
        (DEPTH, KEEPER),
        (LONG_SHOT, SPARE),
        (WIDE, KEEPER),
        (WIDE, SPARE),
        (WIDE, BACKUP),
        (DEEP, KEEPER),
        (DEEP, SPARE),
        (DEEP, BACKUP),
        (DEEP, INJURED),
    ]
    assert planned.cut == ()


def test_a_need_split_by_the_order_keeps_its_drop_for_its_fallbacks() -> None:
    planned = plan_claims(
        [TE, RB],
        [],
        drops=DROPS,
        order=[Step(unit="TE", take=1), Step(unit="RB"), Step(unit="TE")],
        cap=20,
    )

    assert pairs(planned.lines) == [
        (STAR, KEEPER),
        (LONG_SHOT, SPARE),
        (RUNNER_UP, KEEPER),
        (DEPTH, KEEPER),
    ]


def test_a_pickup_moved_first_needs_one_claim_and_the_need_behind_takes_the_next() -> (
    None
):
    planned = plan_claims(
        [TE],
        [BENCH_WIDE],
        drops=DROPS,
        order=[Step(unit="bench wide"), Step(unit="TE")],
        cap=20,
    )

    assert pairs(planned.lines) == [
        (WIDE, KEEPER),
        (STAR, SPARE),
        (RUNNER_UP, SPARE),
        (DEPTH, SPARE),
    ]


def test_past_the_cap_the_lowest_bench_drops_go_first_then_the_deepest_fallbacks() -> (
    None
):
    planned = plan_claims([TE, RB], [BENCH_WIDE, BENCH_DEEP], drops=DROPS, cap=7)

    # The lowest drops go first, the latest pickup's before the earlier one's.
    assert pairs(planned.cut) == [
        (DEEP, KEEPER),
        (WIDE, KEEPER),
        (DEEP, SPARE),
        (WIDE, SPARE),
    ]
    assert pairs(planned.lines) == [
        (STAR, KEEPER),
        (RUNNER_UP, KEEPER),
        (DEPTH, KEEPER),
        (LONG_SHOT, SPARE),
        (WIDE, BACKUP),
        (DEEP, BACKUP),
        (DEEP, INJURED),
    ]
    assert [line.position for line in planned.lines] == list(range(1, 8))


def test_the_cut_never_takes_a_pickups_highest_drop_or_a_needs_first_choice() -> None:
    planned = plan_claims([TE, RB], [BENCH_WIDE], drops=DROPS, cap=1)

    assert pairs(planned.lines) == [
        (STAR, KEEPER),
        (LONG_SHOT, SPARE),
        (WIDE, BACKUP),
    ]


def test_an_order_naming_no_need_or_asking_past_its_targets_is_refused() -> None:
    with pytest.raises(ValueError, match="no need or pickup"):
        plan_claims([TE], [], drops=DROPS, order=[Step(unit="QB")], cap=20)
    with pytest.raises(ValueError, match="more targets than it has"):
        plan_claims(
            [RB], [], drops=DROPS, order=[Step(unit="RB"), Step(unit="RB")], cap=20
        )


def test_a_need_giving_up_its_own_player_spends_none_of_the_drops() -> None:
    kicker = LineupNeed(name="K", targets=(DEEP,), drop=BACKUP)

    planned = plan_claims([kicker, RB], [BENCH_WIDE], drops=(KEEPER, SPARE), cap=20)

    # The kicker replaces the roster's own, so the runner still takes the
    # least valuable drop and the pickup rolls behind him alone.
    assert pairs(planned.lines) == [
        (DEEP, BACKUP),
        (LONG_SHOT, KEEPER),
        (WIDE, KEEPER),
        (WIDE, SPARE),
    ]


def test_a_pickup_past_the_drops_also_claims_into_a_free_place() -> None:
    planned = plan_claims([TE, RB], [BENCH_WIDE], drops=(KEEPER,), cap=20)

    # Where the tight end lands and the runner does not, the runner's free
    # place is still there for the pickup.
    assert pairs(planned.lines)[-2:] == [(WIDE, KEEPER), (WIDE, None)]


def test_a_pickup_at_a_full_position_gives_up_a_player_there() -> None:
    # ESPN refuses the claim dropping anyone else, so the receiver kept for it
    # is out of the drops the next pickup rolls through.
    limits = PositionLimits(
        positions={WIDE: Position.WR, BACKUP: Position.WR, DEEP: Position.RB},
        held={Position.WR: 3},
        limits={Position.WR: 3},
    )

    planned = plan_claims(
        [],
        [BENCH_WIDE, BENCH_DEEP],
        drops=(KEEPER, SPARE, BACKUP),
        cap=20,
        position_limits=limits,
    )

    assert pairs(planned.lines) == [(WIDE, BACKUP), (DEEP, KEEPER)]


def test_a_claim_the_room_fits_alone_does_not_count_on_room_an_earlier_one_took() -> (
    None
):
    limits = PositionLimits(
        positions={WIDE: Position.WR, DEEP: Position.WR, BACKUP: Position.WR},
        held={Position.WR: 2},
        limits={Position.WR: 3},
    )

    planned = plan_claims(
        [],
        [BENCH_WIDE, BENCH_DEEP],
        drops=(KEEPER, SPARE, BACKUP),
        cap=20,
        position_limits=limits,
    )

    assert pairs(planned.lines) == [(WIDE, KEEPER), (DEEP, BACKUP)]


def test_a_fallback_at_another_full_position_is_left_out_and_named() -> None:
    # The need's drop is a runner, which clears no receiver's place.
    limits = PositionLimits(
        positions={RUNNER_UP: Position.WR, KEEPER: Position.RB},
        held={Position.WR: 2},
        limits={Position.WR: 2},
    )

    planned = plan_claims([TE], [], drops=DROPS, cap=20, position_limits=limits)

    assert pairs(planned.lines) == [(STAR, KEEPER), (DEPTH, KEEPER)]
    assert planned.left_out == (LeftOut("TE", RUNNER_UP, Position.WR),)


def test_a_roster_over_a_limit_files_only_claims_that_drop_there() -> None:
    limits = PositionLimits(
        positions={KEEPER: Position.RB, SPARE: Position.RB, WIDE: Position.WR},
        held={Position.RB: 3},
        limits={Position.RB: 2},
    )

    planned = plan_claims(
        [], [BENCH_WIDE], drops=(BACKUP, KEEPER), cap=20, position_limits=limits
    )

    assert pairs(planned.lines) == [(WIDE, KEEPER)]
