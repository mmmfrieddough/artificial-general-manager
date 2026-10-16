"""What the add, drop and claim tools would send, and what they name back."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from espn_fantasy_mcp.writes import WRITE_MODE_VARIABLE
from fantasy_state import read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    KANSAS_CITY,
    NFL_BODY,
    SWID,
    install,
    league_body,
    named_players_body,
    roster_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

RUNNING_BACK = 2
PERIOD = 5

HELD = 400
FREE = 401
FILED = "bb95c842-0000-0000-0000-000000000000"

ROSTER_BODY = roster_body({HELD: RUNNING_BACK})
PLAYERS_BODY = named_players_body(
    {HELD: ("Owen Ours", 2, KANSAS_CITY), FREE: ("Fred Free", 3, KANSAS_CITY)}
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")


def league(*, uses_budget: bool = False) -> MockHandler:
    settings = league_body(
        scoring_period=PERIOD,
        lineup_slot_counts={"0": 1, "2": 1, "20": 5},
        uses_budget=uses_budget,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"id": FILED, "status": "EXECUTED"})
        view = request.url.params.get("view")
        if view == "mRoster":
            return httpx.Response(200, json=ROSTER_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        return httpx.Response(200, json=settings)

    return handler


def call(tool: str, handler: MockHandler, **arguments: Any) -> CallToolResult:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1, burst_requests=100),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    return result


def submitted(tool: str, handler: MockHandler, **arguments: Any) -> tuple[Any, Any]:
    """What the tool sent, and what it answered with."""
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    result = call(tool, recording, **arguments)
    assert not result.is_error, result.content
    (write,) = [request for request in seen if request.method == "POST"]
    return json.loads(write.content), result.structured_content


OWEN = {"player_id": HELD, "name": "Owen Ours", "position": "RB", "pro_team": "KC"}
FRED = {"player_id": FREE, "name": "Fred Free", "position": "WR", "pro_team": "KC"}


@pytest.mark.usefixtures("configured")
def test_an_add_drop_sends_one_transaction_and_names_both_players() -> None:
    sent, result = submitted(
        "espn_add_drop", league(), add_player_id=FREE, drop_player_id=HELD
    )

    assert (sent["type"], sent["memberId"], sent["scoringPeriodId"]) == (
        "FREEAGENT",
        SWID,
        PERIOD,
    )
    assert [(item["playerId"], item["type"]) for item in sent["items"]] == [
        (FREE, "ADD"),
        (HELD, "DROP"),
    ]
    assert sent["items"][1]["fromLineupSlotId"] == RUNNING_BACK
    assert result == {
        "outcome": "accepted",
        "added": FRED,
        "dropped": OWEN,
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.parametrize(
    ("tool", "player", "stage", "named"),
    [
        ("espn_add_free_agent", FREE, "FREEAGENT", ("added", "dropped")),
        ("espn_drop_player", HELD, "ROSTER", ("dropped", "added")),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_lone_add_or_drop_sends_one_item_under_its_own_stage(
    tool: str, player: int, stage: str, named: tuple[str, str]
) -> None:
    sent, result = submitted(tool, league(), player_id=player)

    assert sent["type"] == stage
    assert [item["playerId"] for item in sent["items"]] == [player]
    present, absent = named
    assert result[present]["player_id"] == player
    assert result[absent] is None


@pytest.mark.usefixtures("configured")
def test_a_waiver_claim_goes_with_no_bid_in_a_league_without_a_budget() -> None:
    sent, _ = submitted(
        "espn_submit_waiver_claim", league(), player_id=FREE, drop_player_id=HELD
    )

    assert (sent["type"], sent["bidAmount"]) == ("WAIVER", 0)


@pytest.mark.usefixtures("configured")
def test_a_faab_claim_carries_its_bid_in_a_league_with_a_budget() -> None:
    sent, result = submitted(
        "espn_submit_faab_claim", league(uses_budget=True), player_id=FREE, bid=7
    )

    assert (sent["type"], sent["bidAmount"]) == ("WAIVER", 7)
    assert [item["playerId"] for item in sent["items"]] == [FREE]
    assert result["added"] == FRED


@pytest.mark.parametrize(
    ("tool", "uses_budget", "arguments"),
    [
        ("espn_submit_waiver_claim", True, {}),
        ("espn_submit_faab_claim", False, {"bid": 7}),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_claim_sent_to_the_tool_for_the_other_kind_of_league_is_refused(
    tool: str, uses_budget: bool, arguments: dict[str, int]
) -> None:
    handler = league(uses_budget=uses_budget)

    def unsent(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return handler(request)

    with pytest.raises(ToolError, match="this league"):
        call(tool, unsent, player_id=FREE, **arguments)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("espn_add_free_agent", {"player_id": FREE}),
        ("espn_drop_player", {"player_id": HELD}),
        ("espn_add_drop", {"add_player_id": FREE, "drop_player_id": HELD}),
        ("espn_submit_waiver_claim", {"player_id": FREE}),
        ("espn_submit_faab_claim", {"player_id": FREE, "bid": 7}),
    ],
)
def test_a_write_this_installation_never_permitted_is_not_reported_as_one_made(
    tool: str,
    arguments: dict[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    result = call(tool, unreachable, **arguments)

    assert not result.is_error, result.content
    assert result.structured_content == {
        "outcome": "not_submitted",
        "added": None,
        "dropped": None,
        "transaction_id": None,
        "reason": "disabled",
        "detail": None,
    }


FIRST = "a0000000-0000-4000-8000-000000000001"
SECOND = "a0000000-0000-4000-8000-000000000002"


def claims_pending() -> MockHandler:
    settings = league()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json=[])
        if "mPendingTransactions" in request.url.params.get_list("view"):
            return httpx.Response(
                200,
                json={
                    "pendingTransactions": [
                        {
                            "id": transaction_id,
                            "type": "WAIVER",
                            "status": "PENDING",
                            "executionType": "EXECUTE",
                            "teamId": 4,
                            "memberId": SWID,
                            "scoringPeriodId": PERIOD,
                            "bidAmount": 0,
                            "isLeagueManager": False,
                            "proposedDate": 1792126370371,
                            "subOrder": place,
                            "items": [],
                        }
                        for place, transaction_id in enumerate((FIRST, SECOND), 1)
                    ]
                },
            )
        return settings(request)

    return handler


@pytest.mark.usefixtures("configured")
def test_a_claim_is_withdrawn_by_its_own_id() -> None:
    sent, result = submitted("espn_cancel_waiver_claim", league(), transaction_id=FIRST)

    assert (sent["type"], sent["executionType"], sent["relatedTransactionId"]) == (
        "WAIVER",
        "CANCEL",
        FIRST,
    )
    assert result == {
        "outcome": "accepted",
        "transaction_id": FILED,
        "order": [],
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_reorder_sends_every_claim_in_its_new_place() -> None:
    sent, result = submitted(
        "espn_reorder_waiver_claims",
        claims_pending(),
        transaction_ids=[SECOND, FIRST],
    )

    assert sent == [{"id": SECOND, "subOrder": 1}, {"id": FIRST, "subOrder": 2}]
    assert (result["outcome"], result["order"]) == ("accepted", [SECOND, FIRST])


@pytest.mark.usefixtures("configured")
def test_a_reorder_leaving_a_claim_out_is_refused_before_anything_is_sent() -> None:
    handler = claims_pending()

    def unsent(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return handler(request)

    with pytest.raises(ToolError, match="leaves out"):
        call("espn_reorder_waiver_claims", unsent, transaction_ids=[SECOND])


@pytest.mark.usefixtures("configured")
def test_a_reorder_dry_run_checks_the_order_and_sends_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "dry-run")
    handler = claims_pending()

    def unsent(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return handler(request)

    result = call("espn_reorder_waiver_claims", unsent, transaction_ids=[SECOND, FIRST])

    assert not result.is_error, result.content
    assert result.structured_content["outcome"] == "not_submitted"
    assert result.structured_content["order"] == [SECOND, FIRST]


@pytest.mark.usefixtures("configured")
def test_a_reorder_in_a_league_that_bids_is_refused_before_anything_is_sent() -> None:
    # How ESPN orders claims beside their bids has not been observed.
    with pytest.raises(ToolError, match="bids for players"):
        call(
            "espn_reorder_waiver_claims",
            league(uses_budget=True),
            transaction_ids=[SECOND, FIRST],
        )


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("espn_cancel_waiver_claim", {"transaction_id": FIRST}),
        ("espn_reorder_waiver_claims", {"transaction_ids": [SECOND, FIRST]}),
    ],
)
def test_a_claim_change_this_installation_never_permitted_is_not_one_made(
    tool: str,
    arguments: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    result = call(tool, unreachable, **arguments)

    assert not result.is_error, result.content
    assert result.structured_content == {
        "outcome": "not_submitted",
        "transaction_id": None,
        "order": [],
        "reason": "disabled",
        "detail": None,
    }
