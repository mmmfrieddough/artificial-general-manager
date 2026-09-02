"""A deadline read off the wrong player is silent: the work is paced against a
Monday night kickoff, and the Thursday player it also touches locked first.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from fantasy_engine import LockState, PlayerGame, binding_deadline, player_locks

EASTERN = ZoneInfo("America/New_York")
"""Kickoffs are published on the platform's own wall clock, so a fixture that
reads as a real one is written in it."""

THURSDAY = datetime(2026, 9, 10, 20, 15, tzinfo=EASTERN)
SUNDAY_EARLY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
SUNDAY_NIGHT = datetime(2026, 9, 13, 20, 20, tzinfo=EASTERN)
MONDAY = datetime(2026, 9, 14, 20, 15, tzinfo=EASTERN)

THURSDAY_PLAYER, SUNDAY_RB, SUNDAY_WR, MONDAY_PLAYER = 1, 2, 3, 4
BYE_PLAYER, UNSCHEDULED_PLAYER = 5, 6

WEEK = {
    THURSDAY_PLAYER: PlayerGame(kickoff=THURSDAY),
    SUNDAY_RB: PlayerGame(kickoff=SUNDAY_EARLY),
    SUNDAY_WR: PlayerGame(kickoff=SUNDAY_EARLY),
    MONDAY_PLAYER: PlayerGame(kickoff=MONDAY),
    BYE_PLAYER: None,
    UNSCHEDULED_PLAYER: PlayerGame(kickoff=None),
}

BEFORE_KICKOFF = datetime(2026, 9, 9, 12, 0, tzinfo=EASTERN)


def test_the_deadline_is_the_earliest_lock_a_decision_touches() -> None:
    locks = player_locks(WEEK, now=BEFORE_KICKOFF)

    swap = binding_deadline([locks[MONDAY_PLAYER], locks[THURSDAY_PLAYER]])

    assert swap.at == THURSDAY
    assert swap.players == (THURSDAY_PLAYER,)


def test_players_sharing_a_kickoff_share_the_deadline() -> None:
    locks = player_locks(WEEK, now=BEFORE_KICKOFF)

    swap = binding_deadline([locks[SUNDAY_WR], locks[SUNDAY_RB], locks[MONDAY_PLAYER]])

    assert swap.at == SUNDAY_EARLY
    assert swap.players == (SUNDAY_RB, SUNDAY_WR)


def test_a_player_already_locked_is_named_rather_than_passed_over() -> None:
    # Without `locked`, the swap reads as a Monday-night deadline with all day
    # to spend on it, when half of it can no longer be made at all.
    locks = player_locks(WEEK, now=SUNDAY_NIGHT)

    swap = binding_deadline([locks[MONDAY_PLAYER], locks[SUNDAY_RB]])

    assert swap.locked == (SUNDAY_RB,)
    assert swap.at == MONDAY
    assert swap.players == (MONDAY_PLAYER,)


def test_a_decision_touching_only_locked_players_reports_no_deadline_at_all() -> None:
    # `at` alone reads as a decision under no time pressure. What makes it one
    # that can no longer be made is the players named beside it.
    locks = player_locks(WEEK, now=SUNDAY_NIGHT)

    swap = binding_deadline([locks[THURSDAY_PLAYER], locks[SUNDAY_RB]])

    assert swap.at is None
    assert swap.players == ()
    assert swap.locked == (THURSDAY_PLAYER, SUNDAY_RB)


def test_a_game_with_no_published_kickoff_is_unscheduled_rather_than_open() -> None:
    locks = player_locks(WEEK, now=BEFORE_KICKOFF)

    assert locks[UNSCHEDULED_PLAYER].state is LockState.UNSCHEDULED
    assert locks[UNSCHEDULED_PLAYER].locks_at is None

    swap = binding_deadline([locks[UNSCHEDULED_PLAYER], locks[MONDAY_PLAYER]])
    assert swap.unscheduled == (UNSCHEDULED_PLAYER,)
    assert swap.at == MONDAY


def test_a_player_with_no_game_never_locks_and_binds_nothing() -> None:
    locks = player_locks(WEEK, now=MONDAY)

    assert locks[BYE_PLAYER].state is LockState.NO_GAME

    swap = binding_deadline([locks[BYE_PLAYER]])
    assert swap == binding_deadline([])


def test_either_signal_locks_a_player() -> None:
    reported = player_locks(
        {THURSDAY_PLAYER: PlayerGame(kickoff=THURSDAY, reported_locked=True)},
        now=BEFORE_KICKOFF,
    )
    assert reported[THURSDAY_PLAYER].state is LockState.LOCKED

    # The flag was read a moment ago and the kickoff has since passed. At the
    # kickoff itself the player is gone, not going.
    stale = player_locks(
        {THURSDAY_PLAYER: PlayerGame(kickoff=THURSDAY, reported_locked=False)},
        now=THURSDAY,
    )
    assert stale[THURSDAY_PLAYER].state is LockState.LOCKED
