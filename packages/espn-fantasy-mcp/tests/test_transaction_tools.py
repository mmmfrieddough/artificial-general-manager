"""What a transaction could be reported as on the way to the agent: a bid in a
league that takes none, a drop reported as an add, and a history bounded from
the wrong end.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import read_credentials
from mcp.types import CallToolResult
from synthetic import MEMBERS, SWID, TEAM_ID, install, league_body

CURRENT_WEEK = 5
COUNTERPARTY = 7
ADDED = 4372016
DROPPED = 5081335
TRADED = 3116385

CLAIM_FILED = datetime(2026, 10, 7, 14, 30, tzinfo=UTC)
OFFER_FILED = datetime(2026, 10, 8, 9, 15, tzinfo=UTC)
OFFER_DECLINED = datetime(2026, 10, 8, 9, 40, tzinfo=UTC)
CLAIM_RUNS = datetime(2026, 10, 14, 7, 0, tzinfo=UTC)
OFFER_LAPSES = datetime(2026, 10, 10, 9, 15, tzinfo=UTC)

SLOTS = {"0": 1, "2": 2, "16": 1, "20": 7}


def team_body(team_id: int) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": "SAM",
        "name": f"Team {team_id}",
        "owners": [SWID],
        "playoffSeed": team_id,
        "waiverRank": team_id,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "overall": {
                "wins": 1,
                "losses": 1,
                "ties": 0,
                "pointsFor": 1.0,
                "pointsAgainst": 1.0,
            }
        },
    }


TEAMS_BODY: dict[str, Any] = {
    "teams": [team_body(team_id) for team_id in (TEAM_ID, COUNTERPARTY)],
    "members": MEMBERS,
}


def item(player_id: int, action: str, *, sender: int, receiver: int) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "type": action,
        "fromTeamId": sender,
        "toTeamId": receiver,
        "fromLineupSlotId": -1,
        "toLineupSlotId": -1,
    }


def filed(
    transaction_id: str,
    *,
    team_id: int,
    stage: str,
    at: datetime,
    items: list[dict[str, Any]],
    status: str = "PENDING",
) -> dict[str, Any]:
    return {
        "id": transaction_id,
        "teamId": team_id,
        "memberId": SWID,
        "type": stage,
        "status": status,
        "executionType": "EXECUTE",
        "scoringPeriodId": CURRENT_WEEK,
        # Zero is what every record carries in a league that takes no bids.
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": int(at.timestamp() * 1000),
        "items": items,
    }


PENDING_BODY: dict[str, Any] = {
    "pendingTransactions": [
        filed(
            "31d4e1c2-0000-4000-8000-000000000001",
            team_id=TEAM_ID,
            stage="WAIVER",
            at=CLAIM_FILED,
            items=[
                item(ADDED, "ADD", sender=0, receiver=TEAM_ID),
                item(DROPPED, "DROP", sender=TEAM_ID, receiver=0),
            ],
        )
        | {"processDate": int(CLAIM_RUNS.timestamp() * 1000)},
        filed(
            "31d4e1c2-0000-4000-8000-000000000002",
            team_id=COUNTERPARTY,
            stage="TRADE_PROPOSAL",
            at=OFFER_FILED,
            items=[item(TRADED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID)],
        )
        | {"expirationDate": int(OFFER_LAPSES.timestamp() * 1000)},
    ]
}


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def called(
    tool: str, body: dict[str, Any], *, uses_budget: bool = False, **arguments: Any
) -> Any:
    """One transaction tool, answered from `body` for every view but the two
    the adapter reads to name a team and price a bid."""
    league = league_body(
        scoring_period=CURRENT_WEEK,
        lineup_slot_counts=SLOTS,
        uses_budget=uses_budget,
    )

    def answer(request: httpx.Request) -> httpx.Response:
        view = request.url.params.get("view")
        if view == "mSettings":
            return httpx.Response(200, json=league)
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        return httpx.Response(200, json=body)

    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content["result"]


def outstanding(*, uses_budget: bool = False) -> Any:
    return called(
        "espn_get_pending_transactions", PENDING_BODY, uses_budget=uses_budget
    )


@pytest.mark.usefixtures("configured")
def test_a_league_that_takes_no_bids_reports_none_rather_than_zero() -> None:
    # ESPN sends zero on every claim either way, so the amount alone reads as
    # a claim that offered nothing against one that outbid it.
    without_budget = outstanding()
    with_budget = outstanding(uses_budget=True)

    assert [record["bid_amount"] for record in without_budget] == [None, None]
    assert [record["bid_amount"] for record in with_budget] == [0, 0]


@pytest.mark.usefixtures("configured")
def test_each_outstanding_record_says_when_espn_acts_on_it() -> None:
    # A claim's run and an offer's lapse are what the jobs around them are
    # timed from, and a unit slip moves every one of them silently.
    claim, offer = outstanding()

    assert (claim["processes_at"], claim["expires_at"]) == (
        "2026-10-14T07:00:00Z",
        None,
    )
    assert (offer["processes_at"], offer["expires_at"]) == (
        None,
        "2026-10-10T09:15:00Z",
    )


@pytest.mark.usefixtures("configured")
def test_each_move_keeps_the_player_and_the_direction_it_was_filed_with() -> None:
    # A claim is an add and a drop in one record, and a leg lost or reversed
    # here is a roster the agent believes it has and does not.
    claim, offer = outstanding()

    assert (claim["stage"], claim["scoring_period"]) == ("WAIVER", CURRENT_WEEK)
    assert claim["moves"] == [
        {
            "action": "ADD",
            "player_id": ADDED,
            "from_team_id": 0,
            "to_team_id": TEAM_ID,
        },
        {
            "action": "DROP",
            "player_id": DROPPED,
            "from_team_id": TEAM_ID,
            "to_team_id": 0,
        },
    ]
    # The offer is another team's, and marking it as the owner's own is what
    # turns an offer received into one believed to have been sent.
    assert (claim["is_yours"], offer["is_yours"]) == (True, False)
    assert offer["team_name"] == f"Team {COUNTERPARTY}"


DRAFTED_AT = datetime(2026, 8, 30, 23, 0, tzinfo=UTC)

SWAP = [
    item(TRADED, "TRADE", sender=TEAM_ID, receiver=COUNTERPARTY),
    item(ADDED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID),
]

HISTORY_BODY: dict[str, Any] = {
    "transactions": [
        filed(
            f"31d4e1c2-0000-4000-8000-00000000001{index}",
            team_id=TEAM_ID,
            stage="DRAFT",
            at=DRAFTED_AT,
            items=[item(TRADED + index, "DRAFT", sender=0, receiver=TEAM_ID)],
            status="EXECUTED",
        )
        for index in range(3)
    ]
    + [
        filed(
            "31d4e1c2-0000-4000-8000-000000000020",
            team_id=TEAM_ID,
            stage="FREEAGENT",
            at=CLAIM_FILED,
            items=[item(ADDED, "ADD", sender=0, receiver=TEAM_ID)],
            status="EXECUTED",
        ),
        # The offer stays pending forever, and the record that ended it repeats
        # the offer's own players while reading as something that happened.
        filed(
            "31d4e1c2-0000-4000-8000-000000000030",
            team_id=TEAM_ID,
            stage="TRADE_PROPOSAL",
            at=OFFER_FILED,
            items=SWAP,
        ),
        filed(
            "31d4e1c2-0000-4000-8000-000000000031",
            team_id=COUNTERPARTY,
            stage="TRADE_DECLINE",
            at=OFFER_DECLINED,
            items=SWAP,
            status="EXECUTED",
        ),
    ]
}


def history(**arguments: Any) -> Any:
    return called("espn_get_transactions", HISTORY_BODY, **arguments)


@pytest.mark.usefixtures("configured")
def test_the_history_is_bounded_from_the_newest_end() -> None:
    """A league's history is one record per draft pick before its first waiver
    run, so a bound taken from the other end answers a question about what just
    happened with the draft and reads as a league that has done nothing since.
    """
    assert [record["stage"] for record in history()] == [
        "TRADE_DECLINE",
        "TRADE_PROPOSAL",
        "FREEAGENT",
        "DRAFT",
        "DRAFT",
        "DRAFT",
    ]
    assert [record["stage"] for record in history(limit=1)] == ["TRADE_DECLINE"]


@pytest.mark.usefixtures("configured")
def test_a_record_that_moved_nobody_says_so_whatever_its_status_reads() -> None:
    """A record's status names the stage it was created at and never advances,
    so a decline repeating the refused offer's own players reads EXECUTED while
    the offer it ended still reads PENDING. Left to the reader, that reports a
    trade that never happened as one that did."""
    moved = {record["stage"]: record["players_moved"] for record in history()}

    assert moved == {
        "FREEAGENT": True,
        "TRADE_DECLINE": False,
        "TRADE_PROPOSAL": False,
        # The draft is its own record, and `stage` is what says so.
        "DRAFT": False,
    }
