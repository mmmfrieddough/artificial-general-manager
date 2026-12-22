"""The rules that decide what the tape carries, and what it says it dropped.

Every failure here is silent: a rule that inverts leaves a tape reading as the
complete recent history of a league it is no longer describing.
"""

from datetime import timedelta

from espn_fantasy.league_activity import Activity, Review
from fantasy_reference.tape import CAP, WINDOW, Omission, Tape, material
from fantasy_state import SettingsChange
from sample_league import RUN_AT, filed, move

RECENTLY = RUN_AT - timedelta(hours=1)
EARLIER = RUN_AT - timedelta(hours=5)
LONG_AGO = RUN_AT - WINDOW - timedelta(days=1)

CLAIMED, DROPPED, TRADED = 11, 12, 14
SWAP = (
    move(TRADED, action="TRADE", sender=1, receiver=2),
    move(CLAIMED, action="TRADE", sender=2, receiver=1),
)


def _activities(tape: Tape) -> list[Activity]:
    return [
        event.happened for event in tape.events if isinstance(event.happened, Activity)
    ]


def test_what_happened_reaches_the_tape_and_the_rest_is_counted() -> None:
    """The rules together, because a league's history is mostly the records
    they exclude: one per draft pick, one per lineup change, and the claims
    the owner files, refiles and stacks behind one another. An offer is an
    event the moment it is made."""
    tape = material(
        [
            filed("draft", move(TRADED, action="DRAFT"), stage="DRAFT", at=RECENTLY),
            filed(
                "lineup",
                move(CLAIMED, action="LINEUP", sender=1, receiver=1),
                stage="ROSTER",
                at=RECENTLY,
            ),
            filed("waiting", move(DROPPED), stage="WAIVER", status="PENDING"),
            filed("refiled", move(DROPPED), stage="WAIVER", status="PENDING"),
            filed(
                "withdrawn",
                move(DROPPED),
                stage="WAIVER",
                status="CANCELED",
                execution_type="CANCEL",
                answers="refiled",
            ),
            filed("old", move(DROPPED), at=LONG_AGO),
            filed("added", move(CLAIMED), at=RECENTLY),
            filed("offer", *SWAP, stage="TRADE_PROPOSAL", status="PENDING"),
            filed(
                "backup", move(TRADED), stage="WAIVER", status="PENDING", at=LONG_AGO
            ),
            filed(
                "backup-run",
                move(TRADED),
                stage="WAIVER",
                status="FAILED_PLAYERALREADYDROPPED",
                execution_type="PROCESS",
                by_league_processor=True,
                processed_at=RECENTLY,
                answers="backup",
            ),
            # Another team's decline, which every member reads without the
            # trade it answers.
            filed("declined", stage="TRADE_DECLINE", team_id=2, answers="theirs"),
            # Next week's lineup, set early, under a stage of its own.
            filed(
                "next-week",
                move(CLAIMED, action="LINEUP", sender=0, receiver=0),
                stage="FUTURE_ROSTER",
                at=RECENTLY,
            ),
        ],
        now=RUN_AT,
    )

    assert [(one.transaction_id, one.outcome) for one in _activities(tape)] == [
        ("added", "executed"),
        ("offer", "pending"),
    ]
    assert tape.read == 12
    assert tape.omitted == {
        Omission.NO_MOVE: 3,
        Omission.WAITING_CLAIM: 1,
        Omission.WITHDRAWN_CLAIM: 1,
        Omission.MOOT_CLAIM: 1,
        Omission.UNNAMED_TRADE: 1,
        Omission.OUTSIDE_WINDOW: 1,
    }


def test_a_drop_with_no_add_reaches_the_tape_under_the_lineup_change_s_type() -> None:
    tape = material(
        [
            filed(
                "drop",
                move(DROPPED, action="DROP", sender=1, receiver=0),
                stage="ROSTER",
                at=RECENTLY,
            )
        ],
        now=RUN_AT,
    )

    (drop,) = _activities(tape)
    assert (drop.kind, drop.record.items[0].player_id) == ("add_drop", DROPPED)


def test_a_refused_trade_is_one_event_saying_how_it_ended() -> None:
    """A decline repeats the offer's own items while refusing it, and carries an
    executed status while the offer it answers stays pending. Read record by
    record, a trade that never happened renders here as one that did."""
    tape = material(
        [
            filed("offer", *SWAP, stage="TRADE_PROPOSAL", status="PENDING", at=EARLIER),
            filed("decline", *SWAP, stage="TRADE_DECLINE", answers="offer"),
            filed(
                "mirror",
                *SWAP,
                stage="TRADE_PROPOSAL",
                status="CANCELED",
                execution_type="CANCEL",
                answers="offer",
            ),
        ],
        now=RUN_AT,
    )

    (event,) = tape.events
    assert isinstance(event.happened, Activity)
    assert (event.happened.outcome, event.at) == ("declined", RUN_AT)


def test_a_trade_is_dated_to_its_latest_step() -> None:
    tape = material(
        [
            filed(
                "offer", *SWAP, stage="TRADE_PROPOSAL", status="PENDING", at=LONG_AGO
            ),
            filed(
                "accept",
                stage="TRADE_ACCEPT",
                status=None,
                answers="offer",
                at=EARLIER,
            ),
            filed(
                "executed",
                *SWAP,
                stage="TRADE_ACCEPT",
                execution_type="PROCESS",
                at=RECENTLY,
                processed_at=RECENTLY,
                answers="offer",
            ),
        ],
        now=RUN_AT,
    )

    (event,) = tape.events
    assert isinstance(event.happened, Activity)
    assert (event.happened.outcome, event.happened.accepted_at, event.at) == (
        "executed",
        EARLIER,
        RECENTLY,
    )


def test_a_claim_is_dated_to_the_run_that_decided_it() -> None:
    """A claim filed before the window and run inside it is a move that
    happened inside it, and so is one the run turned down."""
    tape = material(
        [
            filed("won", move(CLAIMED), stage="WAIVER", status="PENDING", at=LONG_AGO),
            filed(
                "won-run",
                move(CLAIMED),
                stage="WAIVER",
                execution_type="PROCESS",
                by_league_processor=True,
                at=RECENTLY,
                processed_at=RECENTLY,
                answers="won",
            ),
            filed("lost", move(DROPPED), stage="WAIVER", status="PENDING", at=LONG_AGO),
            filed(
                "lost-run",
                move(DROPPED),
                stage="WAIVER",
                status="FAILED_INVALIDPLAYERSOURCE",
                execution_type="PROCESS",
                by_league_processor=True,
                at=RECENTLY,
                processed_at=RECENTLY,
                answers="lost",
            ),
        ],
        now=RUN_AT,
    )

    assert [
        (one.outcome, one.detail, event.at)
        for event in tape.events
        if isinstance(one := event.happened, Activity)
    ] == [
        ("failed", "FAILED_INVALIDPLAYERSOURCE", RECENTLY),
        ("granted", None, RECENTLY),
    ]


def test_a_settings_change_reaches_the_tape_while_it_is_inside_the_window() -> None:
    changed = SettingsChange(RECENTLY, (("tradeSettings.vetoVotesRequired", 2, 1),))
    old = SettingsChange(LONG_AGO, (("tradeSettings.vetoVotesRequired", 1, 2),))

    tape = material([], now=RUN_AT, settings=[old, changed])

    assert [event.happened for event in tape.events] == [changed]


ACCEPTED = filed(
    "accept", stage="TRADE_ACCEPT", status=None, answers="offer", at=EARLIER
)
"""All this account reads of a trade between two other teams: that it was
accepted, with nobody named."""


def _trade(tape: Tape) -> Activity:
    (activity,) = _activities(tape)
    return activity


def test_another_team_s_trade_is_named_from_what_the_history_shows_of_it() -> None:
    tape = material([ACCEPTED], now=RUN_AT, reviews={"offer": Review(SWAP, "accepted")})

    assert (_trade(tape).record.items, _trade(tape).outcome) == (SWAP, "accepted")
    assert tape.omitted == {}


def test_a_trade_out_of_review_ends_the_way_the_history_shows() -> None:
    executed = Review(SWAP, "executed", RECENTLY)

    tape = material([ACCEPTED], now=RUN_AT, reviews={"offer": executed})

    (event,) = tape.events
    assert (_trade(tape).outcome, event.at) == ("executed", RECENTLY)


def test_a_trade_the_history_shows_nothing_of_stays_unnamed() -> None:
    tape = material([ACCEPTED], now=RUN_AT, reviews={})

    assert tape.events == ()
    assert tape.omitted == {Omission.UNNAMED_TRADE: 1}


def test_the_cap_keeps_the_newest_and_counts_what_it_left() -> None:
    over = 3
    history = [
        filed(f"move-{index}", move(CLAIMED), at=RUN_AT - timedelta(minutes=index))
        for index in range(CAP + over)
    ]

    tape = material(history, now=RUN_AT)

    assert len(tape.events) == CAP
    assert tape.omitted == {Omission.OVER_CAP: over}
    assert tape.events[-1].at == RUN_AT
    assert tape.events[0].at == RUN_AT - timedelta(minutes=CAP - 1)


def test_the_order_espn_answered_in_does_not_decide_which_events_survive() -> None:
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
    assert (tape.read, tape.omitted) == (1, {Omission.NO_MOVE: 1})


def test_the_window_starts_at_a_midnight_and_holds_through_the_day() -> None:
    midnight = RUN_AT.replace(hour=0, minute=0) - WINDOW + timedelta(days=1)
    history = [
        filed("added", move(CLAIMED), at=midnight + timedelta(minutes=30)),
        filed("earlier", move(DROPPED), at=midnight - timedelta(minutes=30)),
    ]
    morning = material(history, now=RUN_AT.replace(hour=0, minute=1))
    evening = material(history, now=RUN_AT.replace(hour=23, minute=59))

    assert morning.since == evening.since == midnight
    assert [a.transaction_id for a in _activities(morning)] == ["added"]
    assert [a.transaction_id for a in _activities(evening)] == ["added"]
