"""Event detection failures that either spam the owner or say nothing."""

from typing import Any

import pytest
from espn_fantasy.transactions import parse_transactions
from fantasy_events.events import TRANSACTION_EXECUTED, Event, executed_transactions

FIRST = "006e2049-fae1-4a9d-ad4b-725b7e0c6d54"
SECOND = "bb95c842-0000-4000-8000-000000000001"


def record(transaction_id: str) -> dict[str, Any]:
    return {
        "id": transaction_id,
        "type": "WAIVER",
        "status": "EXECUTED",
        "executionType": "EXECUTE",
        "teamId": 1,
        "memberId": "{SWID}",
        "bidAmount": 0,
        "isLeagueManager": False,
        "scoringPeriodId": 3,
        "proposedDate": 1787292996379,
        "items": [],
    }


def history(*ids: str) -> Any:
    return parse_transactions({"transactions": [record(one) for one in ids]})


def test_a_transaction_already_seen_is_not_announced_twice() -> None:
    # The whole history comes back on every poll, so anything that does not
    # remember what it read announces the season every five minutes.
    seen: set[str] = set()

    first = executed_transactions(history(FIRST), seen)
    again = executed_transactions(history(FIRST), seen)

    assert [event.subject for event in first] == [FIRST]
    assert again == ()


def test_a_transaction_that_appeared_since_the_last_poll_is_announced() -> None:
    seen: set[str] = set()
    executed_transactions(history(FIRST), seen)

    (event,) = executed_transactions(history(FIRST, SECOND), seen)

    assert event == Event(
        kind=TRANSACTION_EXECUTED, subject=SECOND, scoring_period=3, version=1
    )


@pytest.mark.parametrize("carried", ["kind", "subject", "scoring_period", "version"])
def test_an_event_says_what_to_go_and_read_rather_than_what_to_conclude(
    carried: str,
) -> None:
    # A thin envelope is the contract: the turn it wakes reloads state, so a
    # field carrying an opinion here would be one formed from older data.
    (event,) = executed_transactions(history(FIRST), set())

    assert getattr(event, carried) is not None
    assert set(vars(Event).get("__slots__", ())) == {
        "kind",
        "subject",
        "scoring_period",
        "version",
    }
