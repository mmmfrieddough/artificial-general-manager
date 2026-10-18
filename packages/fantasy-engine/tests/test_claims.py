"""A claim list worked out in prose ships with holes nobody sees until the run.

A fallback filed where it can win beside its first choice, two claims counting
on one drop, a claim with no room for its player, and a place in the order
spent on the claim the owner wanted less all read as an ordinary list. ESPN
settles it without a word about any of them, so the simulation is the only
place they show.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

import pytest
from fantasy_engine.claims import (
    BenchPickup,
    Chain,
    LineupNeed,
    ScenarioRun,
    Step,
    TakenSet,
    claim_scenarios,
    compile_claims,
    plan_claims,
    simulate_claims,
)

KEEPER, SPARE, BACKUP, INJURED = 1, 2, 3, 4
STAR, RUNNER_UP, DEPTH, LONG_SHOT = 11, 12, 13, 14

PLACED = frozenset({KEEPER, SPARE, BACKUP})
CAPACITY = 3
"""Every place filled, so a claim with no drop has nowhere to put his player."""

RANK, LAST = 2, 10

TONIGHT = datetime(2026, 10, 21, 7, tzinfo=UTC)
TOMORROW = datetime(2026, 10, 22, 7, tzinfo=UTC)


def run(
    chains: Sequence[Chain],
    *,
    taken: Sequence[int] = (),
    placed: frozenset[int] = PLACED,
    reserve: frozenset[int] = frozenset(),
    roster_valid: bool = True,
    clears_at: Mapping[int, datetime | None] | None = None,
) -> ScenarioRun:
    (answered,) = simulate_claims(
        compile_claims(chains),
        [TakenSet(name="case", taken=tuple(taken))],
        placed=placed,
        reserve=reserve,
        capacity=CAPACITY,
        roster_valid=roster_valid,
        clears_at=clears_at or {},
        rank=RANK,
        last=LAST,
    )
    return answered


def outcomes(answered: ScenarioRun) -> list[str]:
    return [result.outcome for result in answered.results]


def test_a_ranked_chain_takes_its_first_available_target_and_no_other() -> None:
    # Every target drops the same player, so once the first wins the rest find
    # their drop gone rather than winning beside him.
    answered = run([Chain("receiver", targets=(STAR, RUNNER_UP), drops=(SPARE,))])

    assert outcomes(answered) == ["won", "drop gone"]
    assert answered.added == (STAR,)
    assert answered.dropped == (SPARE,)


def test_the_fallback_wins_when_the_first_choice_is_taken() -> None:
    answered = run(
        [Chain("receiver", targets=(STAR, RUNNER_UP), drops=(SPARE,))],
        taken=[STAR],
    )

    assert outcomes(answered) == ["player gone", "won"]
    assert answered.added == (RUNNER_UP,)


def test_a_second_drop_is_used_only_once_an_earlier_claim_has_spent_the_first() -> None:
    chains = [
        Chain("runner", targets=(STAR,), drops=(SPARE,)),
        Chain("receiver", targets=(RUNNER_UP,), drops=(SPARE, BACKUP)),
    ]

    both = run(chains)
    alone = run(chains, taken=[STAR])

    assert outcomes(both) == ["won", "drop gone", "won"]
    assert both.dropped == (SPARE, BACKUP)
    assert outcomes(alone) == ["player gone", "won", "already yours"]
    assert alone.dropped == (SPARE,)


def test_a_split_chain_succeeds_once_between_its_parts() -> None:
    # The fallback sits in a later chain naming the same drop, behind another
    # chain's first choice, and whichever part wins first spends the drop.
    chains = [
        Chain("receiver", targets=(STAR,), drops=(SPARE,)),
        Chain("runner", targets=(DEPTH,), drops=(BACKUP,)),
        Chain("receiver fallback", targets=(RUNNER_UP,), drops=(SPARE,)),
    ]

    first = run(chains)
    fallback = run(chains, taken=[STAR])

    assert outcomes(first) == ["won", "won", "drop gone"]
    assert first.empty_chains == ()
    assert outcomes(fallback) == ["player gone", "won", "won"]
    assert fallback.added == (DEPTH, RUNNER_UP)


def test_a_claim_with_no_drop_needs_a_place_free_when_it_is_tried() -> None:
    chains = [Chain("depth", targets=(DEPTH,))]

    full = run(chains)
    room = run(chains, placed=PLACED - {SPARE})

    assert outcomes(full) == ["no free place"]
    assert outcomes(room) == ["won"]
    assert room.open_spots == 0


def test_dropping_a_player_from_injured_reserve_frees_no_place() -> None:
    # He is held outside the roster's places, so the player taken on for him
    # still needs one of them.
    answered = run(
        [Chain("depth", targets=(DEPTH,), drops=(INJURED,))],
        reserve=frozenset({INJURED}),
    )

    assert outcomes(answered) == ["no free place"]


def test_the_first_win_sends_every_later_line_to_the_back_of_the_order() -> None:
    chains = [
        Chain("receiver", targets=(STAR,), drops=(SPARE,)),
        Chain("runner", targets=(DEPTH,), drops=(BACKUP,)),
    ]

    won = run(chains)
    lost = run(chains, taken=[STAR])

    assert [result.place for result in won.results] == [RANK, LAST]
    # A claim on a player already gone costs nothing, so the place holds.
    assert [result.place for result in lost.results] == [RANK, RANK]


def test_lines_clearing_at_different_runs_are_tried_run_by_run() -> None:
    # A claim settles at the run its player clears, so a fallback clearing
    # tonight wins before his first choice, who clears tomorrow, is tried.
    answered = run(
        [Chain("receiver", targets=(STAR, RUNNER_UP), drops=(SPARE,))],
        clears_at={STAR: TOMORROW, RUNNER_UP: TONIGHT},
    )

    assert outcomes(answered) == ["drop gone", "won"]
    assert [result.place for result in answered.results] == [LAST, RANK]
    assert answered.added == (RUNNER_UP,)


def test_a_line_whose_run_is_unpublished_is_tried_after_every_published_one() -> None:
    answered = run(
        [Chain("receiver", targets=(STAR, RUNNER_UP), drops=(SPARE,))],
        clears_at={STAR: None, RUNNER_UP: TONIGHT},
    )

    assert outcomes(answered) == ["drop gone", "won"]


def test_a_player_already_won_fails_every_later_claim_on_him() -> None:
    answered = run(
        [
            Chain("receiver", targets=(STAR,), drops=(SPARE,)),
            Chain("receiver again", targets=(STAR,), drops=(BACKUP,)),
        ]
    )

    assert outcomes(answered) == ["won", "already yours"]
    assert answered.dropped == (SPARE,)


def test_a_ranked_chain_naming_several_drops_is_refused() -> None:
    with pytest.raises(ValueError, match="several targets and names several drops"):
        compile_claims(
            [Chain("receiver", targets=(STAR, RUNNER_UP), drops=(SPARE, BACKUP))]
        )


def test_first_choices_taken_takes_one_target_from_each_group_sharing_a_drop() -> None:
    lines = compile_claims(
        [
            Chain("receiver", targets=(STAR,), drops=(SPARE,)),
            Chain("runner", targets=(DEPTH,)),
            Chain("receiver fallback", targets=(RUNNER_UP,), drops=(SPARE,)),
            Chain("depth", targets=(LONG_SHOT,)),
        ]
    )

    nobody, first_choices = claim_scenarios(lines, contested=(), named=())

    assert nobody.taken == ()
    assert first_choices.taken == (STAR, DEPTH, LONG_SHOT)


def test_a_chain_naming_several_drops_is_a_group_of_its_own() -> None:
    # It names drops other chains spend so that it can win beside them, and
    # comes away with nothing once they have spent every one.
    chains = [
        Chain("runner", targets=(STAR,), drops=(SPARE,)),
        Chain("receiver", targets=(RUNNER_UP,), drops=(BACKUP,)),
        Chain("tight end", targets=(DEPTH,), drops=(SPARE, BACKUP)),
    ]

    _, first_choices = claim_scenarios(compile_claims(chains), contested=(), named=())
    spent = run(chains)

    assert first_choices.taken == (STAR, RUNNER_UP, DEPTH)
    assert outcomes(spent) == ["won", "won", "drop gone", "drop gone"]
    assert [(empty.chain, empty.reason) for empty in spent.empty_chains] == [
        ("tight end", "drop gone")
    ]


def test_a_group_left_with_nothing_says_why() -> None:
    chains = [
        Chain("receiver", targets=(STAR,), drops=(SPARE,)),
        Chain("runner", targets=(DEPTH,)),
    ]

    taken = run(chains, taken=[STAR])
    blocked = run(chains, roster_valid=False)

    assert [(empty.chain, empty.reason) for empty in taken.empty_chains] == [
        ("receiver", "every target gone"),
        ("runner", "no free place"),
    ]
    assert [(empty.chain, empty.reason) for empty in blocked.empty_chains] == [
        ("receiver", "roster invalid"),
        ("runner", "roster invalid"),
    ]


ROLLING = (KEEPER, SPARE, BACKUP)
"""Every place's player, least valuable first, for pickups that each give up
whoever is least valuable when their turn comes."""


def test_each_pickup_reaches_only_the_drops_the_ones_ahead_could_have_spent() -> None:
    chains = [
        Chain(name="first", targets=(STAR,), drops=ROLLING),
        Chain(name="second", targets=(RUNNER_UP,), drops=ROLLING),
        Chain(name="third", targets=(DEPTH,), drops=ROLLING),
    ]

    lines = compile_claims(chains)

    assert [(line.add, line.drop) for line in lines] == [
        (STAR, KEEPER),
        (RUNNER_UP, KEEPER),
        (RUNNER_UP, SPARE),
        (DEPTH, KEEPER),
        (DEPTH, SPARE),
        (DEPTH, BACKUP),
    ]


def test_a_pickup_gives_up_the_least_valuable_player_left_when_it_is_tried() -> None:
    chains = [
        Chain(name="first", targets=(STAR,), drops=ROLLING),
        Chain(name="second", targets=(RUNNER_UP,), drops=ROLLING),
    ]

    assert run(chains).dropped == (KEEPER, SPARE)
    assert run(chains, taken=[STAR]).dropped == (KEEPER,)


def test_no_drop_past_one_nobody_ahead_names_is_reached() -> None:
    chains = [
        Chain(name="lineup", targets=(STAR,), drops=(SPARE,)),
        Chain(name="bench", targets=(RUNNER_UP,), drops=ROLLING),
    ]

    # Nobody ahead can spend the first drop, so it is always there.
    assert [line.drop for line in compile_claims(chains)] == [SPARE, KEEPER]


TE = LineupNeed(name="TE", targets=(STAR, RUNNER_UP, DEPTH))
RB = LineupNeed(name="RB", targets=(LONG_SHOT,))
WIDE, DEEP = 21, 22
BENCH_WIDE = BenchPickup(name="bench wide", target=WIDE)
BENCH_DEEP = BenchPickup(name="bench deep", target=DEEP)
DROPS = (KEEPER, SPARE, BACKUP, INJURED)


def pairs(lines: Sequence[object]) -> list[tuple[int, int | None]]:
    return [(line.add, line.drop) for line in lines]  # type: ignore[attr-defined]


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
    # The fallbacks still give up the first choice's drop, so one tight end
    # lands at most, whoever is taken.
    for taken in ((), (STAR,)):
        (answered,) = simulate_claims(
            planned.lines,
            [TakenSet(name="case", taken=taken)],
            placed=PLACED,
            reserve=frozenset(),
            capacity=CAPACITY,
            roster_valid=True,
            clears_at={},
            rank=RANK,
            last=LAST,
        )
        assert len(set(answered.added) & set(TE.targets)) == 1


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
