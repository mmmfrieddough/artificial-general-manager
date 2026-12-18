"""Transaction readings that look settled and are not, and the reverse."""

from typing import Any

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import (
    FREE_AGENCY,
    read_pending_transactions,
    read_transactions,
    resolutions,
)
from espn_fantasy.transactions import (
    LEAGUE_PROCESSOR_MEMBER,
    parse_pending_transactions,
    parse_transactions,
    trade_inbox,
    waiver_claims,
)
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio

OUR_TEAM = 4
OTHER_TEAM = 1
THIRD_TEAM = 2
OFFERED_AT = 1_755_000_000_000
ANSWERED_AT = 1_755_000_060_000


def item(
    player_id: int,
    *,
    action: str = "TRADE",
    from_team: int = 0,
    to_team: int = 0,
) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "type": action,
        "fromTeamId": from_team,
        "toTeamId": to_team,
        "fromLineupSlotId": -1,
        "toLineupSlotId": -1,
    }


def record_body(
    transaction_id: str,
    kind: str,
    *,
    status: str | None = "EXECUTED",
    execution_type: str = "EXECUTE",
    team_id: int = OUR_TEAM,
    member_id: str | None = SWID,
    related: str | None = None,
    proposed: int = OFFERED_AT,
    items: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": transaction_id,
        "type": kind,
        "executionType": execution_type,
        "teamId": team_id,
        "proposedDate": proposed,
        "scoringPeriodId": 1,
        "bidAmount": 0,
        "isLeagueManager": False,
        "items": items if items is not None else [],
    }
    # Absent rather than null: an acceptance record carries no status key.
    if status is not None:
        body["status"] = status
    if member_id is not None:
        body["memberId"] = member_id
    if related is not None:
        body["relatedTransactionId"] = related
    return body | extra


def test_a_declined_offer_is_answered_while_still_reading_as_pending() -> None:
    history = parse_transactions(
        {
            "transactions": [
                record_body(
                    "decline", "TRADE_DECLINE", proposed=ANSWERED_AT, related="offer"
                ),
                record_body(
                    "mirror",
                    "TRADE_PROPOSAL",
                    status="CANCELED",
                    execution_type="CANCEL",
                    proposed=ANSWERED_AT,
                    related="offer",
                ),
                record_body("offer", "TRADE_PROPOSAL", status="PENDING"),
                record_body("live", "TRADE_PROPOSAL", status="PENDING"),
            ]
        }
    )

    # The offer's own fields are what mislead: the decline leaves them alone.
    offer = next(record for record in history if record.transaction_id == "offer")
    assert offer.status == "PENDING"

    answers = resolutions(history)
    assert {record.stage for record in answers["offer"]} == {
        "TRADE_DECLINE",
        "TRADE_PROPOSAL",
    }
    assert "live" not in answers
    # An answer read before the offer it answers would invert the whole feed.
    assert [record.transaction_id for record in history][-2:] == ["decline", "mirror"]


def test_an_acceptance_record_carrying_no_status_parses() -> None:
    (accepted,) = parse_transactions(
        {"transactions": [record_body("accept", "TRADE_ACCEPT", status=None)]}
    )

    assert accepted.status is None


def test_a_drop_riding_in_a_trade_leaves_for_the_pool() -> None:
    # ESPN names -1 as the destination of a drop in a trade, where a drop on
    # its own names the pool, and both leave the player on no team.
    (trade,) = parse_transactions(
        {
            "transactions": [
                record_body(
                    "trade",
                    "TRADE_ACCEPT",
                    items=[
                        item(1, from_team=OUR_TEAM, to_team=OTHER_TEAM),
                        item(2, action="DROP", from_team=OUR_TEAM, to_team=-1),
                    ],
                )
            ]
        }
    )

    assert [entry.to_team_id for entry in trade.items] == [OTHER_TEAM, FREE_AGENCY]


def test_espns_own_job_is_not_handed_back_as_a_member() -> None:
    (processed,) = parse_transactions(
        {
            "transactions": [
                record_body(
                    "claim",
                    "WAIVER",
                    member_id=LEAGUE_PROCESSOR_MEMBER,
                    processDate=ANSWERED_AT,
                )
            ]
        }
    )

    assert processed.member_id is None
    assert processed.processed_at is not None


def test_nothing_pending_drops_the_key_and_is_not_a_failure() -> None:
    assert parse_pending_transactions({"status": {}, "draftDetail": {}}) == ()


async def test_a_body_espn_sent_nothing_in_is_not_read_as_nothing_pending() -> None:
    # What the transactions sub-resource answers this view with.
    http = build_client(
        lambda request: httpx.Response(200, content=b""), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_pending_transactions(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()


def test_a_period_with_no_moves_answers_without_its_key() -> None:
    """As ESPN answered a scoring period nothing was filed in."""
    assert (
        parse_transactions({"status": {}, "draftDetail": {}, "scoringPeriodId": 14})
        == ()
    )


@pytest.mark.parametrize(
    "body",
    [
        # The league's own body, which a view ESPN did not honour answers with.
        {"status": {}, "settings": {"name": "League"}, "teams": [], "members": []},
        {},
    ],
)
def test_a_history_ESPN_did_not_answer_is_a_failure(body: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        parse_transactions(body)


def test_the_inbox_sorts_by_who_owes_the_answer() -> None:
    pending = parse_pending_transactions(
        {
            "pendingTransactions": [
                record_body(
                    "theirs",
                    "TRADE_PROPOSAL",
                    status="PENDING",
                    team_id=OTHER_TEAM,
                    items=[item(4429795, from_team=OTHER_TEAM, to_team=OUR_TEAM)],
                ),
                record_body(
                    "ours",
                    "TRADE_PROPOSAL",
                    status="PENDING",
                    items=[item(3139477, from_team=OUR_TEAM, to_team=OTHER_TEAM)],
                ),
                record_body(
                    "reviewing",
                    "TRADE_ACCEPT",
                    status="PENDING",
                    items=[item(-16033, from_team=OUR_TEAM, to_team=OTHER_TEAM)],
                ),
                record_body(
                    "elsewhere",
                    "TRADE_ACCEPT",
                    status="PENDING",
                    team_id=OTHER_TEAM,
                    items=[item(4241457, from_team=OTHER_TEAM, to_team=THIRD_TEAM)],
                ),
                record_body("claim", "WAIVER", status="PENDING"),
            ]
        }
    )

    inbox = trade_inbox(pending, team_id=OUR_TEAM)

    assert [record.transaction_id for record in inbox.incoming] == ["theirs"]
    assert [record.transaction_id for record in inbox.outgoing] == ["ours"]
    # A trade under review is visible league-wide, so being shown one is not
    # being in one.
    assert [record.transaction_id for record in inbox.under_review] == ["reviewing"]


async def test_the_pending_read_asks_the_league_rather_than_the_sub_resource() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"pendingTransactions": []})

    http = build_client(handler, clock=FakeClock())
    try:
        outstanding = await read_pending_transactions(
            http, season=2026, league_id=9998887
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/seasons/2026/segments/0/leagues/9998887")
    assert request.url.params.get("view") == "mPendingTransactions"
    assert outstanding == ()


async def test_claim_order_is_read_by_asking_for_the_teams_beside_pending() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"pendingTransactions": [], "teams": []})

    http = build_client(handler, clock=FakeClock())
    try:
        await read_pending_transactions(
            http, season=2026, league_id=9998887, claim_order=True
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.params.get_list("view") == ["mPendingTransactions", "mTeam"]


def test_a_pending_claim_carries_its_place_and_a_history_record_none() -> None:
    (claimed,) = parse_pending_transactions(
        {
            "pendingTransactions": [
                record_body("claim", "WAIVER", status="PENDING", subOrder=2)
            ]
        }
    )
    (filed,) = parse_transactions(
        {"transactions": [record_body("claim", "WAIVER", status="PENDING")]}
    )

    assert (claimed.claim_order, filed.claim_order) == (2, None)


async def test_a_past_period_is_asked_for_by_name_and_the_current_one_is_not() -> None:
    # ESPN answers the history for one period per request, the current one
    # unless the request names another, so a period lost on the way reads the
    # current week back as the one asked about.
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"transactions": []})

    http = build_client(handler, clock=FakeClock())
    try:
        await read_transactions(http, season=2026, league_id=9998887, scoring_period=3)
        await read_transactions(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()

    past, current = seen
    assert past.url.params.get("view") == "mTransactions2"
    assert past.url.params.get("scoringPeriodId") == "3"
    assert "scoringPeriodId" not in current.url.params


def test_a_claim_carried_by_two_views_is_one_claim() -> None:
    # An outstanding claim sits in the history view as well as the pending one,
    # so the two read together would count every live bid twice.
    filed = record_body("claim-1", "WAIVER", status="PENDING", bidAmount=7)
    records = parse_transactions({"transactions": [filed, filed]})

    assert [claim.transaction_id for claim in waiver_claims(records)] == ["claim-1"]


def test_the_record_a_run_writes_is_not_a_second_claim() -> None:
    # Processing never touches the claim it resolves; it writes a fresh record
    # naming it, which read as a claim of its own doubles the comparable.
    records = parse_transactions(
        {
            "transactions": [
                record_body("claim-1", "WAIVER", status="PENDING", bidAmount=7),
                record_body(
                    "mirror-1",
                    "WAIVER",
                    status="EXECUTED",
                    related="claim-1",
                    bidAmount=7,
                ),
            ]
        }
    )

    claims = waiver_claims(records)
    assert [claim.transaction_id for claim in claims] == ["claim-1"]
    assert claims[0].bid_amount == 7


def test_a_cancellation_carries_no_bid_and_is_not_one() -> None:
    # The cancelling record reads zero rather than the bid it withdraws, so
    # taking it for a claim anchors a market estimate to a bid nobody made.
    records = parse_transactions(
        {
            "transactions": [
                record_body("claim-1", "WAIVER", status="PENDING", bidAmount=12),
                record_body(
                    "cancel-1",
                    "WAIVER",
                    status="CANCELED",
                    execution_type="CANCEL",
                    related="claim-1",
                    bidAmount=0,
                ),
            ]
        }
    )

    assert [(c.transaction_id, c.bid_amount) for c in waiver_claims(records)] == [
        ("claim-1", 12)
    ]


def test_a_trade_is_not_a_claim() -> None:
    records = parse_transactions(
        {"transactions": [record_body("offer-1", "TRADE_PROPOSAL", status="PENDING")]}
    )

    assert waiver_claims(records) == ()
