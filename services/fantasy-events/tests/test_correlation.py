"""Every failure here reaches the owner as a message, or as the absence of one.
A move announced twice reads as two moves, a refused trade announced from the
record that refused it reads as a completed one, and a claim collapsed into its
own execution loses the half the owner could still have acted on.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from espn_fantasy import (
    ActivityMessage,
    ActivityTopic,
    MoveStage,
    Transaction,
    TransactionItem,
)
from espn_fantasy.activity import EVENT_NAMES
from fantasy_events.cadence import MonitoredSource
from fantasy_events.correlation import (
    ACTIVITY_STAGES,
    Move,
    MoveSide,
    Observation,
    activity_moves,
    correlate,
    transaction_moves,
)

FILED = datetime(2026, 9, 15, 21, 0, tzinfo=UTC)
PROCESSED = datetime(2026, 9, 16, 7, 3, tzinfo=UTC)
PLAYER, FREE_AGENCY, CLAIMING_TEAM, OTHER_TEAM = 3117251, 0, 4, 1


def item(
    player_id: int = PLAYER,
    *,
    from_team_id: int = FREE_AGENCY,
    to_team_id: int = CLAIMING_TEAM,
    action: str = "ADD",
) -> TransactionItem:
    return TransactionItem(
        player_id=player_id,
        action=action,
        from_team_id=from_team_id,
        to_team_id=to_team_id,
        from_lineup_slot_id=-1,
        to_lineup_slot_id=-1,
    )


def transaction(
    transaction_id: str,
    *,
    stage: str = "WAIVER",
    status: str | None = "PENDING",
    execution_type: str = "EXECUTE",
    proposed_at: datetime = FILED,
    processed_at: datetime | None = None,
    related_transaction_id: str | None = None,
    items: tuple[TransactionItem, ...] = (),
) -> Transaction:
    return Transaction(
        transaction_id=transaction_id,
        team_id=CLAIMING_TEAM,
        member_id="{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}",
        filed_by_league_processor=False,
        stage=stage,
        status=status,
        execution_type=execution_type,
        scoring_period=2,
        bid_amount=0,
        is_league_manager=False,
        proposed_at=proposed_at,
        expires_at=None,
        accepted_at=None,
        processed_at=processed_at,
        related_transaction_id=related_transaction_id,
        team_responses={},
        items=items or (item(),),
    )


def message(
    event: str,
    *,
    occurred_at: datetime = PROCESSED,
    target_id: int | None = PLAYER,
    from_team_id: int | None = None,
    to_team_id: int | None = CLAIMING_TEAM,
) -> ActivityMessage:
    return ActivityMessage(
        message_id=f"message-{event}",
        event_type_id=178,
        event=event,
        occurred_at=occurred_at,
        author="{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}",
        target_id=target_id,
        from_team_id=from_team_id,
        to_team_id=to_team_id,
    )


def topic(*messages: ActivityMessage) -> ActivityTopic:
    return ActivityTopic(
        topic_id="topic",
        topic_type="ACTIVITY_TRANSACTIONS",
        occurred_at=PROCESSED,
        messages=messages,
    )


def moves(observations: tuple[Observation, ...]) -> list[tuple[int, MoveSide]]:
    return [
        (observation.move.team_id, observation.move.side)
        for observation in observations
    ]


def test_an_add_seen_in_the_feed_and_in_the_history_is_one_move() -> None:
    """The feed states only the team a player joined, so a key holding both
    ends would leave every free-agent add uncorrelated."""
    added = transaction(
        "add", stage="FREEAGENT", status="EXECUTED", processed_at=PROCESSED
    )
    announced = topic(message("TRANSACTION_FREEAGENT_ADD"))

    observed = correlate(
        transaction_moves([added], source=MonitoredSource.TRANSACTIONS)
        + activity_moves([announced])
    )

    assert moves(observed) == [(CLAIMING_TEAM, MoveSide.JOINED)]
    assert observed[0].source is MonitoredSource.TRANSACTIONS


def test_a_snapshot_seeing_the_same_move_late_does_not_report_it_again() -> None:
    """A snapshot can be two poll intervals behind: one to notice, and one more
    because the poll may be answered from a document as old as the interval."""
    move = Move(
        player_id=PLAYER,
        team_id=CLAIMING_TEAM,
        side=MoveSide.JOINED,
        stage=MoveStage.EXECUTED,
    )
    feed = Observation(
        move=move, source=MonitoredSource.RECENT_ACTIVITY, at=PROCESSED, record_id="m"
    )
    snapshot = Observation(
        move=move,
        source=MonitoredSource.LEAGUE_SNAPSHOT,
        at=PROCESSED + 2 * timedelta(minutes=10),
        record_id=None,
    )

    assert correlate((feed, snapshot)) == (feed,)


def test_the_same_move_far_enough_apart_is_two_moves() -> None:
    move = Move(
        player_id=PLAYER,
        team_id=CLAIMING_TEAM,
        side=MoveSide.LEFT,
        stage=MoveStage.EXECUTED,
    )
    dropped = Observation(
        move=move,
        source=MonitoredSource.RECENT_ACTIVITY,
        at=PROCESSED,
        record_id="first",
    )
    dropped_again = Observation(
        move=move,
        source=MonitoredSource.RECENT_ACTIVITY,
        at=PROCESSED + timedelta(hours=6),
        record_id="second",
    )

    assert correlate((dropped, dropped_again)) == (dropped, dropped_again)


def test_filing_a_claim_and_winning_it_stay_two_changes() -> None:
    """Processing writes a second record naming the first, so the history read
    after the run must report the grant while the read before it reports the
    filing."""
    filed = transaction("claim")
    granted = transaction(
        "granted",
        status="EXECUTED",
        execution_type="PROCESS",
        processed_at=PROCESSED,
        related_transaction_id="claim",
    )

    while_outstanding = transaction_moves(
        [filed], source=MonitoredSource.PENDING_TRANSACTIONS
    )
    once_granted = transaction_moves(
        [filed, granted], source=MonitoredSource.TRANSACTIONS
    )

    assert [observation.move.stage for observation in while_outstanding] == [
        MoveStage.PROPOSED
    ]
    assert [
        (observation.record_id, observation.move.stage) for observation in once_granted
    ] == [("granted", MoveStage.EXECUTED)]


def test_the_record_that_refuses_a_trade_does_not_report_it_as_made() -> None:
    """A decline repeats the offer's own items while refusing it, so reading
    them announces a trade that nobody made."""
    offer = transaction("offer", stage="TRADE_PROPOSAL")
    decline = transaction(
        "decline",
        stage="TRADE_DECLINE",
        status="EXECUTED",
        related_transaction_id="offer",
    )
    mirror = transaction(
        "mirror",
        stage="TRADE_PROPOSAL",
        status="CANCELED",
        execution_type="CANCEL",
        related_transaction_id="offer",
    )

    observed = transaction_moves(
        [offer, decline, mirror], source=MonitoredSource.PENDING_TRANSACTIONS
    )

    assert observed == ()


def test_an_offer_its_proposer_pulled_back_is_not_a_live_move() -> None:
    """Withdrawing is marked by execution type, and what status the record
    carries has not been observed."""
    withdrawn = transaction(
        "withdrawn", stage="TRADE_PROPOSAL", status=None, execution_type="CANCEL"
    )

    assert transaction_moves([withdrawn], source=MonitoredSource.TRANSACTIONS) == ()


def test_an_acceptance_awaiting_review_has_not_moved_anybody_yet() -> None:
    """The acceptance is the one record type carrying no status key at all, so
    its stage comes from whether ESPN's own job has acted."""
    accepted = transaction("accept", stage="TRADE_ACCEPT", status=None)
    executed = transaction(
        "executed",
        stage="TRADE_ACCEPT",
        status=None,
        execution_type="PROCESS",
        processed_at=PROCESSED,
    )

    staged = [
        observation.move.stage
        for observation in transaction_moves(
            [accepted, executed], source=MonitoredSource.TRANSACTIONS
        )
    ]

    assert staged == [MoveStage.PROPOSED, MoveStage.EXECUTED]


def test_an_outstanding_claim_is_stamped_when_it_was_filed() -> None:
    """A pending record's processing date is the deadline ESPN published for
    it, so reading it there would place the move in the future."""
    pending = transaction("claim", processed_at=PROCESSED)

    observed = transaction_moves([pending], source=MonitoredSource.PENDING_TRANSACTIONS)

    assert [observation.at for observation in observed] == [FILED]


def test_a_trade_moves_a_player_out_of_one_team_and_into_the_other() -> None:
    traded = transaction(
        "trade",
        stage="TRADE_ACCEPT",
        status=None,
        execution_type="PROCESS",
        processed_at=PROCESSED,
        items=(
            item(from_team_id=OTHER_TEAM, to_team_id=CLAIMING_TEAM, action="TRADE"),
        ),
    )

    assert moves(transaction_moves([traded], source=MonitoredSource.TRANSACTIONS)) == [
        (CLAIMING_TEAM, MoveSide.JOINED),
        (OTHER_TEAM, MoveSide.LEFT),
    ]


def test_free_agency_is_not_a_team_a_player_joined_or_left() -> None:
    dropped = transaction(
        "drop",
        stage="FREEAGENT",
        status="EXECUTED",
        processed_at=PROCESSED,
        items=(
            item(from_team_id=CLAIMING_TEAM, to_team_id=FREE_AGENCY, action="DROP"),
        ),
    )

    assert moves(transaction_moves([dropped], source=MonitoredSource.TRANSACTIONS)) == [
        (CLAIMING_TEAM, MoveSide.LEFT)
    ]


def test_draft_picks_are_not_moves_the_service_reports() -> None:
    picks = [
        transaction(f"pick-{round_}", stage="DRAFT", status="EXECUTED")
        for round_ in range(3)
    ]

    assert transaction_moves(picks, source=MonitoredSource.TRANSACTIONS) == ()


def test_a_lineup_change_inside_one_team_is_not_a_move() -> None:
    lineup = transaction(
        "lineup",
        stage="ROSTER",
        status="EXECUTED",
        items=(item(from_team_id=CLAIMING_TEAM, to_team_id=CLAIMING_TEAM),),
    )

    assert transaction_moves([lineup], source=MonitoredSource.TRANSACTIONS) == ()


def test_a_trade_offer_is_read_under_the_id_espn_actually_emits() -> None:
    """ESPN names an offer under two message types and the observed league sent
    the second, so matching the first alone sees no trades at all."""
    offered = topic(message("TRANSACTION_TRADE_PROPOSAL_TRADE"))

    assert [observation.move.stage for observation in activity_moves([offered])] == [
        MoveStage.PROPOSED
    ]


def test_feed_events_that_answer_a_move_rather_than_make_one_are_skipped() -> None:
    answers = topic(
        message("TRANSACTION_TRADE_ACCEPT"),
        message("TRANSACTION_TRADE_DECLINE"),
        message("TRANSACTION_TRADE_VETO"),
    )

    assert activity_moves([answers]) == ()


def test_a_feed_message_naming_no_team_yields_nothing() -> None:
    """The feed states a team only where it has one to state, and a move needs
    one, so this change arrives through the transaction views instead."""
    teamless = topic(message("TRANSACTION_FREEAGENT_DROP", to_team_id=None))

    assert activity_moves([teamless]) == ()


def test_an_unnamed_feed_event_is_skipped_rather_than_guessed_at() -> None:
    """The feed carries well over a hundred message types and the library names
    only the transaction ones, so the rest arrive with no event name."""
    unknown = topic(replace(message("TRANSACTION_FREEAGENT_ADD"), event=None))

    assert activity_moves([unknown]) == ()


def test_every_feed_event_read_here_is_one_the_library_decodes() -> None:
    """The two tables agree only by spelling, and a name that stops matching
    turns a move into an event this module has no opinion on and drops."""
    assert set(ACTIVITY_STAGES) <= set(EVENT_NAMES.values())
