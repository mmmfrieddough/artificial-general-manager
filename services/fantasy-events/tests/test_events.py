"""Event detection failures that either spam the owner or say nothing."""

from typing import Any

import pytest
from espn_fantasy.transactions import parse_transactions
from fantasy_events.events import TRANSACTION_EXECUTED, Event, executed_transactions

EXECUTED_CLAIM = "006e2049-fae1-4a9d-ad4b-725b7e0c6d54"
LATER_CLAIM = "bb95c842-0000-4000-8000-000000000001"
WITHDRAWN = "c1d2e3f4-0000-4000-8000-000000000002"
UNANSWERED_OFFER = "d4e5f6a7-0000-4000-8000-000000000003"


def record(
    transaction_id: str,
    *,
    stage: str = "WAIVER",
    status: str | None = "EXECUTED",
    execution_type: str = "EXECUTE",
) -> dict[str, Any]:
    return {
        "id": transaction_id,
        "type": stage,
        "status": status,
        "executionType": execution_type,
        "teamId": 1,
        "memberId": "{SWID}",
        "bidAmount": 0,
        "isLeagueManager": False,
        "scoringPeriodId": 3,
        "proposedDate": 1787292996379,
        "items": [],
    }


def history(*records: dict[str, Any]) -> Any:
    return parse_transactions({"transactions": list(records)})


def test_a_transaction_already_seen_is_not_announced_twice() -> None:
    # The whole history comes back on every poll, so anything that does not
    # remember what it read announces the season every five minutes.
    seen = {EXECUTED_CLAIM}

    assert executed_transactions(history(record(EXECUTED_CLAIM)), seen) == ()


def test_a_transaction_that_appeared_since_the_last_poll_is_announced() -> None:
    seen = {EXECUTED_CLAIM}

    (event,) = executed_transactions(
        history(record(EXECUTED_CLAIM), record(LATER_CLAIM)), seen
    )

    assert event == Event(
        kind=TRANSACTION_EXECUTED, subject=LATER_CLAIM, scoring_period=3, version=1
    )


def test_a_stage_that_is_not_something_happening_is_not_announced() -> None:
    # The history carries every stage a record passed through, so a claim the
    # owner withdrew and an offer nobody has answered are both sitting in it.
    # Waking someone for those is worse than saying nothing.
    announced = executed_transactions(
        history(
            record(WITHDRAWN, status="CANCELED", execution_type="CANCEL"),
            record(UNANSWERED_OFFER, stage="TRADE_PROPOSAL", status="PENDING"),
            record(EXECUTED_CLAIM),
        ),
        set(),
    )

    assert [event.subject for event in announced] == [EXECUTED_CLAIM]


def test_detection_leaves_marking_seen_to_whoever_delivers() -> None:
    # An event marked seen before it is delivered is one a failed delivery
    # loses for good, and the stub standing in for delivery today cannot fail.
    seen: set[str] = set()

    executed_transactions(history(record(EXECUTED_CLAIM)), seen)

    assert seen == set()


@pytest.mark.parametrize("carried", ["kind", "subject", "scoring_period", "version"])
def test_an_event_says_what_to_go_and_read_rather_than_what_to_conclude(
    carried: str,
) -> None:
    # A thin envelope is the contract: the turn it wakes reloads state, so a
    # field carrying an opinion here would be one formed from older data.
    (event,) = executed_transactions(history(record(EXECUTED_CLAIM)), set())

    assert getattr(event, carried) is not None
    assert set(Event.__slots__) == {"kind", "subject", "scoring_period", "version"}
