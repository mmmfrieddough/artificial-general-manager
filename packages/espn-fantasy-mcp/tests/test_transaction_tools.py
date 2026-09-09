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
) -> dict[str, Any]:
    return {
        "id": transaction_id,
        "teamId": team_id,
        "memberId": SWID,
        "type": stage,
        "status": "PENDING",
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
        ),
        filed(
            "31d4e1c2-0000-4000-8000-000000000002",
            team_id=COUNTERPARTY,
            stage="TRADE_PROPOSAL",
            at=OFFER_FILED,
            items=[item(TRADED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID)],
        ),
    ]
}


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def outstanding(*, uses_budget: bool = False) -> Any:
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
        return httpx.Response(200, json=PENDING_BODY)

    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )

    result = anyio.run(
        build_server(connect).call_tool, "espn_get_pending_transactions", {}
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content["result"]


@pytest.mark.usefixtures("configured")
def test_a_league_that_takes_no_bids_reports_none_rather_than_zero() -> None:
    # ESPN sends zero on every claim either way, so the amount alone reads as
    # a claim that offered nothing against one that outbid it.
    without_budget = outstanding()
    with_budget = outstanding(uses_budget=True)

    assert [record["bid_amount"] for record in without_budget] == [None, None]
    assert [record["bid_amount"] for record in with_budget] == [0, 0]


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

HISTORY_BODY: dict[str, Any] = {
    "transactions": [
        filed(
            f"31d4e1c2-0000-4000-8000-00000000001{index}",
            team_id=TEAM_ID,
            stage="DRAFT",
            at=DRAFTED_AT,
            items=[item(TRADED + index, "DRAFT", sender=0, receiver=TEAM_ID)],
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
        )
    ]
}


def history(*, limit: int | None = None) -> Any:
    league = league_body(scoring_period=CURRENT_WEEK, lineup_slot_counts=SLOTS)

    def answer(request: httpx.Request) -> httpx.Response:
        view = request.url.params.get("view")
        if view == "mSettings":
            return httpx.Response(200, json=league)
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        return httpx.Response(200, json=HISTORY_BODY)

    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )

    result = anyio.run(
        build_server(connect).call_tool,
        "espn_get_transactions",
        {} if limit is None else {"limit": limit},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content["result"]


@pytest.mark.usefixtures("configured")
def test_the_history_is_bounded_from_the_newest_end() -> None:
    """A league's history is one record per draft pick before its first waiver
    run, so a bound taken from the other end answers a question about what just
    happened with the draft and reads as a league that has done nothing since.
    """
    assert [record["stage"] for record in history()] == [
        "FREEAGENT",
        "DRAFT",
        "DRAFT",
        "DRAFT",
    ]
    assert [record["stage"] for record in history(limit=1)] == ["FREEAGENT"]
