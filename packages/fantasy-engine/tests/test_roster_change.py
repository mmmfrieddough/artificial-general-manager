"""An add priced without the place it spends looks like a free improvement.

Every failure here answers with a pair that reads as ordinary: one the roster
has no room for, one whose drop opens nothing, and one whose gain was made by
counting a figure nobody published as zero.
"""

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    Holding,
    LineupCandidate,
    PlayerGame,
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
UPGRADE, SCRUB, UNPROJECTED, RIVAL, RESERVE = 7, 8, 9, 10, 11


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
    candidate(SCRUB, RB_SLOTS, BENCH, 1.0),
    candidate(UNPROJECTED, WR_SLOTS, BENCH, None),
    candidate(RIVAL, RB_SLOTS, BENCH, 9.0),
)

FACTS = (
    *(
        TransactionPlayer(
            player_id=player.player_id,
            holding=Holding.ROSTERED,
            game=PlayerGame(kickoff=SUNDAY),
        )
        for player in ROSTER
        if player.player_id != QB
    ),
    TransactionPlayer(QB, Holding.ROSTERED, PlayerGame(kickoff=THURSDAY)),
    TransactionPlayer(RESERVE, Holding.INJURED_RESERVE, PlayerGame(kickoff=SUNDAY)),
    TransactionPlayer(UPGRADE, Holding.AVAILABLE, PlayerGame(kickoff=SUNDAY)),
    TransactionPlayer(SCRUB, Holding.AVAILABLE, PlayerGame(kickoff=SUNDAY)),
    TransactionPlayer(UNPROJECTED, Holding.AVAILABLE, PlayerGame(kickoff=SUNDAY)),
    TransactionPlayer(RIVAL, Holding.HELD_ELSEWHERE, PlayerGame(kickoff=SUNDAY)),
)


def simulate(
    *changes: RosterChange, roster: tuple[LineupCandidate, ...] = ROSTER
) -> RosterChangeComparison:
    return simulate_roster_change(
        roster,
        AVAILABLE,
        changes,
        named=FACTS,
        starting_slots=STARTING,
        capacity=CAPACITY,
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

    assert simulated.current_points == pytest.approx(BEST_NOW)
    assert outcome.check.legal
    assert outcome.lineup_points == pytest.approx(20.0 + 15.0 + 14.0 + 12.0)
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


def test_a_player_another_team_holds_is_not_an_add() -> None:
    outcome = simulate(
        RosterChange(
            "take their runner", add=frozenset({RIVAL}), drop=frozenset({BENCH_RUNNER})
        )
    ).changes[0]

    assert faults(outcome.check) == [TransactionFault.UNAVAILABLE]


def test_a_gain_is_withheld_where_a_seat_holds_a_player_with_no_figure() -> None:
    # The receiver starting has no published projection, so neither lineup can
    # be totalled. A gain here would be the difference between two sums that
    # each counted him as zero, and it would read as measured.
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

    assert simulated.current_points is None
    assert outcome.check.legal
    assert outcome.lineup is not None
    assert outcome.lineup_points is None
    assert outcome.gain is None


def test_adding_a_player_with_no_figure_cannot_be_shown_to_improve_the_lineup() -> None:
    # He is never started against a published figure, so the pair reads as
    # worth nothing and the answer names him rather than pricing him.
    outcome = simulate(
        RosterChange(
            "speculate", add=frozenset({UNPROJECTED}), drop=frozenset({BENCH_RUNNER})
        )
    ).changes[0]

    assert outcome.gain == pytest.approx(0.0)
    assert outcome.lineup is not None
    assert UNPROJECTED in outcome.lineup.unprojected


def test_a_transaction_naming_a_player_it_carries_no_facts_for_is_refused() -> None:
    with pytest.raises(ValueError, match="no facts"):
        validate_transaction(
            FACTS,
            RosterChange("", add=frozenset({999})),
            rostered=len(ROSTER),
            capacity=CAPACITY,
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
            now=FRIDAY,
        )
