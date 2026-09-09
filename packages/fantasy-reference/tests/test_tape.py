"""The rules that decide what the tape carries, and what it says it dropped.

Every failure here is silent: a rule that inverts leaves a tape reading as the
complete recent history of a league it is no longer describing.
"""

from datetime import timedelta

from fantasy_reference.tape import CAP, WINDOW, Omission, material
from sample_league import RUN_AT, filed, move

RECENTLY = RUN_AT - timedelta(hours=1)
LONG_AGO = RUN_AT - WINDOW - timedelta(days=1)

CLAIMED, DROPPED, TRADED = 11, 12, 14


def test_only_a_player_changing_hands_reaches_the_tape() -> None:
    """The four rules together, because a league's history is mostly the three
    they exclude: one record per draft pick, one per lineup change, and one per
    stage an offer passed through."""
    tape = material(
        [
            filed("draft", move(TRADED, action="DRAFT"), stage="DRAFT", at=RECENTLY),
            filed(
                "lineup",
                move(CLAIMED, action="LINEUP", sender=1, receiver=1),
                stage="ROSTER",
                at=RECENTLY,
            ),
            filed(
                "offer",
                move(TRADED, action="TRADE", sender=1, receiver=2),
                stage="TRADE_PROPOSAL",
                status="CANCELED",
                at=RECENTLY,
            ),
            filed("old", move(DROPPED), at=LONG_AGO),
            filed("added", move(CLAIMED), at=RECENTLY),
        ],
        now=RUN_AT,
    )

    assert [event.items[0].player_id for event in tape.events] == [CLAIMED]
    assert tape.read == 5
    assert tape.omitted == {
        Omission.DRAFT: 1,
        Omission.NO_MOVE: 1,
        Omission.UNEXECUTED: 1,
        Omission.OUTSIDE_WINDOW: 1,
    }


def test_a_claim_is_dated_to_the_run_that_processed_it() -> None:
    """A claim filed before the window and run inside it is a move that
    happened inside it. Dating it to the filing drops the player the owner is
    holding now."""
    tape = material(
        [
            filed(
                "claim",
                move(CLAIMED),
                stage="WAIVER",
                at=LONG_AGO,
                processed_at=RECENTLY,
            )
        ],
        now=RUN_AT,
    )

    assert [event.at for event in tape.events] == [RECENTLY]
    assert tape.omitted == {}


def test_the_cap_keeps_the_newest_and_counts_what_it_left() -> None:
    over = 3
    history = [
        filed(f"move-{index}", move(CLAIMED), at=RUN_AT - timedelta(minutes=index))
        for index in range(CAP + over)
    ]

    tape = material(history, now=RUN_AT)

    assert len(tape.events) == CAP
    assert tape.omitted == {Omission.OVER_CAP: over}
    # Newest last, and the three oldest are the ones gone.
    assert tape.events[-1].at == RUN_AT
    assert tape.events[0].at == RUN_AT - timedelta(minutes=CAP - 1)


def test_the_order_espn_answered_in_does_not_decide_which_moves_survive() -> None:
    """Position in ESPN's array is not a stated order, so a history read back
    in a different one would otherwise cap away a different three."""
    history = [
        filed(f"move-{index}", move(CLAIMED), at=RUN_AT - timedelta(minutes=index))
        for index in range(CAP + 3)
    ]

    assert material(history, now=RUN_AT) == material(
        list(reversed(history)), now=RUN_AT
    )


def test_a_tape_the_rules_emptied_says_how_many_records_it_read() -> None:
    """An empty tape and an unread history render the same block otherwise."""
    tape = material([filed("draft", move(TRADED), stage="DRAFT")], now=RUN_AT)

    assert tape.events == ()
    assert (tape.read, tape.omitted) == (1, {Omission.DRAFT: 1})
