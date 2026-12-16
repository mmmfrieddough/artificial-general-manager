"""An add priced without the place it spends looks like a free improvement.

Every failure here answers with a pair that reads as ordinary: one the roster
has no room for, and one whose drop opens nothing.
"""

from collections import Counter
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    Holding,
    LineupCandidate,
    PlayerGame,
    Position,
    RosterChange,
    RosterChangeComparison,
    TransactionCheck,
    TransactionFault,
    TransactionPlayer,
    simulate_roster_change,
    validate_transaction,
)

EASTERN = ZoneInfo("America/New_York")
THURSDAY = datetime(2026, 9, 10, 20, 15, tzinfo=EASTERN)
SUNDAY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
FRIDAY = datetime(2026, 9, 11, 12, 0, tzinfo=EASTERN)
"""After the Thursday game and before the Sunday ones."""

QB_SLOT, RB_SLOT, WR_SLOT, FLEX, BENCH = 0, 2, 4, 23, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}
CAPACITY = 6
"""Four seats and two bench places, which the roster below fills exactly."""

QB_SLOTS = frozenset({QB_SLOT, BENCH})
RB_SLOTS = frozenset({RB_SLOT, FLEX, BENCH})
WR_SLOTS = frozenset({WR_SLOT, FLEX, BENCH})

QB, RB, WR, FLEX_RUNNER, BENCH_RECEIVER, BENCH_RUNNER = 1, 2, 3, 4, 5, 6
UPGRADE, UNPROJECTED, RIVAL, RESERVE = 7, 8, 9, 10


def candidate(
    player_id: int,
    eligible: frozenset[int],
    slot: int,
    projection: float | None,
    kickoff: datetime = SUNDAY,
) -> LineupCandidate:
    return LineupCandidate(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=kickoff),
        projection=projection,
        ruled_out=False,
    )


ROSTER = (
    candidate(QB, QB_SLOTS, QB_SLOT, 20.0, THURSDAY),
    candidate(RB, RB_SLOTS, RB_SLOT, 15.0),
    candidate(WR, WR_SLOTS, WR_SLOT, 12.0),
    candidate(FLEX_RUNNER, RB_SLOTS, FLEX, 10.0),
    candidate(BENCH_RECEIVER, WR_SLOTS, BENCH, 4.0),
    candidate(BENCH_RUNNER, RB_SLOTS, BENCH, 3.0),
)
BEST_NOW = 20.0 + 15.0 + 12.0 + 10.0

AVAILABLE = (
    candidate(UPGRADE, WR_SLOTS, BENCH, 14.0),
    candidate(UNPROJECTED, WR_SLOTS, BENCH, None),
    candidate(RIVAL, RB_SLOTS, BENCH, 9.0),
)

POSITIONS = {
    QB: Position.QB,
    RB: Position.RB,
    FLEX_RUNNER: Position.RB,
    BENCH_RUNNER: Position.RB,
    RIVAL: Position.RB,
    WR: Position.WR,
    BENCH_RECEIVER: Position.WR,
    UPGRADE: Position.WR,
    UNPROJECTED: Position.WR,
    RESERVE: Position.WR,
}
HELD = Counter(POSITIONS[player.player_id] for player in ROSTER)
"""The roster above, injured reserve out."""

FACTS = (
    *(
        TransactionPlayer(
            player_id=player.player_id,
            holding=Holding.ROSTERED,
            game=PlayerGame(kickoff=SUNDAY),
            position=POSITIONS[player.player_id],
        )
        for player in ROSTER
        if player.player_id != QB
    ),
    TransactionPlayer(QB, Holding.ROSTERED, PlayerGame(kickoff=THURSDAY), Position.QB),
    *(
        TransactionPlayer(
            player_id, holding, PlayerGame(kickoff=SUNDAY), POSITIONS[player_id]
        )
        for player_id, holding in (
            (RESERVE, Holding.INJURED_RESERVE),
            (UPGRADE, Holding.AVAILABLE),
            (UNPROJECTED, Holding.AVAILABLE),
            (RIVAL, Holding.HELD_ELSEWHERE),
        )
    ),
)


def simulate(
    *changes: RosterChange,
    roster: tuple[LineupCandidate, ...] = ROSTER,
    limits: dict[Position, int] | None = None,
) -> RosterChangeComparison:
    return simulate_roster_change(
        roster,
        AVAILABLE,
        changes,
        named=FACTS,
        starting_slots=STARTING,
        capacity=CAPACITY,
        by_position=HELD,
        limits=limits or {},
        now=FRIDAY,
    )


def faults(check: TransactionCheck) -> list[TransactionFault]:
    return [problem.fault for problem in check.problems]


def test_a_pair_is_worth_the_lineup_it_leaves_rather_than_the_player_it_takes() -> None:
    # The receiver added is worth 14 and the runner he displaces from the flex
    # is worth 10. Priced on the add alone the pair reads as 14 points of
    # improvement, four times what it is.
    simulated = simulate(
        RosterChange(
            "upgrade the flex", add=frozenset({UPGRADE}), drop=frozenset({BENCH_RUNNER})
        )
    )
    outcome = simulated.changes[0]

    assert simulated.current.total_points == pytest.approx(BEST_NOW)
    assert outcome.check.legal
    assert outcome.lineup is not None
    assert outcome.lineup.total_points == pytest.approx(20.0 + 15.0 + 14.0 + 12.0)
    assert outcome.gain == pytest.approx(14.0 - 10.0)
    assert outcome.check.open_spots_after == 0


def test_an_add_the_roster_has_no_place_for_is_not_legal() -> None:
    # The roster is full, so this pair is missing its drop. Answered as legal
    # it is a claim the platform refuses, or one it processes by dropping
    # somebody nobody chose.
    outcome = simulate(RosterChange("just add him", add=frozenset({UPGRADE}))).changes[
        0
    ]

    assert faults(outcome.check) == [TransactionFault.OVER_ROSTER_LIMIT]
    assert outcome.check.open_spots == 0
    assert outcome.check.open_spots_after == -1
    assert outcome.lineup is None
    assert outcome.gain is None


def test_dropping_from_injured_reserve_opens_no_place_on_the_roster() -> None:
    # ESPN carries the injured reserve place beside the roster's own rather
    # than inside it, so this pair still has no room for what it adds.
    outcome = simulate(
        RosterChange(
            "pay for him from the reserve",
            add=frozenset({UPGRADE}),
            drop=frozenset({RESERVE}),
        )
    ).changes[0]

    assert faults(outcome.check) == [TransactionFault.OVER_ROSTER_LIMIT]
    assert outcome.check.open_spots_after == -1


def test_a_player_whose_roster_move_has_locked_can_be_neither_added_nor_dropped() -> (
    None
):
    outcome = simulate(
        RosterChange(
            "cut the quarterback", add=frozenset({UPGRADE}), drop=frozenset({QB})
        )
    ).changes[0]

    assert faults(outcome.check) == [TransactionFault.LOCKED]
    assert outcome.check.deadline.locked == (QB,)
    assert outcome.lineup is None


def test_an_add_at_a_position_held_to_its_limit_needs_a_drop_there() -> None:
    swap_out_runner, swap_out_receiver = simulate(
        RosterChange(
            "for the runner", add=frozenset({UPGRADE}), drop=frozenset({BENCH_RUNNER})
        ),
        RosterChange(
            "for the receiver",
            add=frozenset({UPGRADE}),
            drop=frozenset({BENCH_RECEIVER}),
        ),
        limits={Position.WR: 2},
    ).changes

    assert faults(swap_out_runner.check) == [TransactionFault.OVER_POSITION_LIMIT]
    assert swap_out_runner.check.problems[0].position is Position.WR
    assert swap_out_receiver.check.legal


def test_a_roster_over_a_limit_is_refused_a_move_at_any_other_position() -> None:
    # A league manager can lower a limit below what a roster holds, and ESPN
    # then judges every move on the whole roster it leaves.
    receivers, runners = simulate(
        RosterChange(
            "receiver for receiver",
            add=frozenset({UPGRADE}),
            drop=frozenset({BENCH_RECEIVER}),
        ),
        RosterChange(
            "receiver for runner",
            add=frozenset({UPGRADE}),
            drop=frozenset({BENCH_RUNNER}),
        ),
        limits={Position.RB: 2},
    ).changes

    assert faults(receivers.check) == [TransactionFault.OVER_POSITION_LIMIT]
    assert receivers.check.problems[0].position is Position.RB
    assert runners.check.legal


def test_a_drop_from_injured_reserve_clears_no_position() -> None:
    outcome = simulate(
        RosterChange(
            "pay for him from the reserve",
            add=frozenset({UPGRADE}),
            drop=frozenset({RESERVE}),
        ),
        limits={Position.WR: 2},
    ).changes[0]

    assert faults(outcome.check) == [
        TransactionFault.OVER_ROSTER_LIMIT,
        TransactionFault.OVER_POSITION_LIMIT,
    ]


def test_a_player_another_team_holds_is_not_an_add() -> None:
    outcome = simulate(
        RosterChange(
            "take their runner", add=frozenset({RIVAL}), drop=frozenset({BENCH_RUNNER})
        )
    ).changes[0]

    assert faults(outcome.check) == [TransactionFault.UNAVAILABLE]


def test_a_starter_espn_projects_nothing_for_is_priced_at_zero() -> None:
    # The receiver starting has no published projection, so he scores zero:
    # the bench receiver takes his seat now, and the upgrade takes it after.
    roster = tuple(
        replace(player, projection=None) if player.player_id == WR else player
        for player in ROSTER
    )
    simulated = simulate(
        RosterChange(
            "upgrade the flex", add=frozenset({UPGRADE}), drop=frozenset({BENCH_RUNNER})
        ),
        roster=roster,
    )
    outcome = simulated.changes[0]

    assert simulated.current.total_points == 20.0 + 15.0 + 4.0 + 10.0
    assert outcome.check.legal
    assert outcome.gain == pytest.approx(10.0)


def test_adding_a_player_espn_projects_nothing_for_gains_nothing() -> None:
    # He scores zero and never starts, so the pair is worth nothing.
    outcome = simulate(
        RosterChange(
            "speculate", add=frozenset({UNPROJECTED}), drop=frozenset({BENCH_RUNNER})
        )
    ).changes[0]

    assert outcome.gain == pytest.approx(0.0)
    assert outcome.lineup is not None
    assert UNPROJECTED not in {p.player_id for p in outcome.lineup.placements}


def test_a_transaction_naming_a_player_it_carries_no_facts_for_is_refused() -> None:
    with pytest.raises(ValueError, match="no facts"):
        validate_transaction(
            FACTS,
            RosterChange("", add=frozenset({999})),
            rostered=len(ROSTER),
            capacity=CAPACITY,
            by_position=HELD,
            limits={},
            now=FRIDAY,
        )


def test_a_transaction_that_adds_and_drops_nobody_is_refused() -> None:
    # Taking no action is what the changes are priced against, so answering
    # this one legal offers a transaction as an option twice.
    with pytest.raises(ValueError, match="adds and drops nobody"):
        validate_transaction(
            FACTS,
            RosterChange("do nothing"),
            rostered=len(ROSTER),
            capacity=CAPACITY,
            by_position=HELD,
            limits={},
            now=FRIDAY,
        )
