"""What an add, a drop, or a claim puts on the wire, and what it reads to send it."""

import json
from collections.abc import Awaitable, Callable

import httpx
import pytest
from conftest import FakeClock, MockHandler, build_client
from espn_fantasy import (
    AcquisitionWriteRefusal,
    RosterMove,
    cancel_waiver_claim,
    check_claim_order,
    classify_acquisition_write_refusal,
    file_waiver_claim,
    plan_roster_move,
    write_claim_order,
    write_roster_move,
)
from espn_fantasy.transport import EspnErrorEnvelope, EspnHttpClient, EspnStatusError
from test_lineup_writes import roster_body

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
MEMBER_ID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
FILED = "bb95c842-0000-4000-8000-000000000000"

RUNNING_BACK = 2
BENCH = 20

HELD = 16800
FREE = 4372016


def typed(status_code: int, error_type: str, message: str) -> EspnStatusError:
    return EspnStatusError(
        "waiver_claim_write", status_code, EspnErrorEnvelope((message,), error_type)
    )


def test_each_bound_on_a_bid_is_named_apart() -> None:
    assert (
        classify_acquisition_write_refusal(
            typed(
                409,
                "TRAN_ACQUISITION_BUDGET_EXCEEDED",
                "Acquisition budget of 100 exceeded.",
            )
        )
        is AcquisitionWriteRefusal.OVER_BUDGET
    )
    assert (
        classify_acquisition_write_refusal(
            typed(
                409,
                "TRAN_ACQUISITION_BUDGET_MINIMUM",
                "Transaction bid of 0 is less than the minimum of 1.",
            )
        )
        is AcquisitionWriteRefusal.BELOW_MINIMUM_BID
    )


def test_a_position_over_its_limit_is_named() -> None:
    assert (
        classify_acquisition_write_refusal(
            typed(
                409,
                "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED",
                "Too many players with default position K (maximum 1).",
            )
        )
        is AcquisitionWriteRefusal.OVER_POSITION_LIMIT
    )


def test_a_claim_on_a_player_not_on_waivers_is_named() -> None:
    assert (
        classify_acquisition_write_refusal(
            typed(409, "TRAN_PLAYER_NOT_WAIVERS", "Jaylen Waddle is not on waivers")
        )
        is AcquisitionWriteRefusal.NOT_ON_WAIVERS
    )


def test_a_type_this_has_no_grounds_for_is_reported_rather_than_guessed_at() -> None:
    refusal = typed(409, "TRAN_SOMETHING_ESPN_KNOWS", "Roster is full.")

    assert (
        classify_acquisition_write_refusal(refusal)
        is AcquisitionWriteRefusal.UNCLASSIFIED
    )
    assert refusal.detail == "Roster is full."


async def plan(
    handler: MockHandler, *, add: int | None, drop: int | None
) -> RosterMove:
    http = build_client(handler, clock=FakeClock())
    try:
        return await plan_roster_move(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            add=add,
            drop=drop,
        )
    finally:
        await http.aclose()


def roster(slots: dict[int, int]) -> MockHandler:
    return lambda request: httpx.Response(200, json=roster_body(slots))


def unreachable(request: httpx.Request) -> httpx.Response:
    raise AssertionError("a request left the process")


async def test_a_drop_names_the_slot_its_player_holds_now() -> None:
    move = await plan(roster({HELD: RUNNING_BACK}), add=FREE, drop=HELD)

    assert move == RosterMove(add=FREE, drop=HELD, drop_from_slot_id=RUNNING_BACK)


async def test_a_drop_of_a_player_this_roster_does_not_hold_is_refused() -> None:
    with pytest.raises(ValueError, match=f"not on this roster: {FREE}"):
        await plan(roster({HELD: RUNNING_BACK}), add=None, drop=FREE)


async def test_an_add_alone_carries_nothing_of_the_roster_and_reads_nothing() -> None:
    move = await plan(unreachable, add=FREE, drop=None)

    assert move == RosterMove(add=FREE, drop=None, drop_from_slot_id=None)


async def test_a_move_naming_nobody_or_one_player_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one player"):
        await plan(unreachable, add=None, drop=None)
    with pytest.raises(ValueError, match="both added and dropped"):
        await plan(unreachable, add=HELD, drop=HELD)


async def sent(move: RosterMove, *, bid: int | None = None) -> dict[str, object]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": FILED, "status": "EXECUTED"})

    http = build_client(handler, clock=FakeClock())
    try:
        if bid is None:
            filed = await write_roster_move(
                http,
                season=SEASON,
                league_id=LEAGUE_ID,
                team_id=TEAM_ID,
                scoring_period=6,
                member_id=MEMBER_ID,
                move=move,
            )
        else:
            filed = await file_waiver_claim(
                http,
                season=SEASON,
                league_id=LEAGUE_ID,
                team_id=TEAM_ID,
                scoring_period=6,
                member_id=MEMBER_ID,
                move=move,
                bid=bid,
            )
    finally:
        await http.aclose()
    (request,) = seen
    assert filed == FILED
    assert request.method == "POST"
    assert request.url.host == "lm-api-writes.fantasy.espn.com"
    assert request.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    body: dict[str, object] = json.loads(request.content)
    return body


ADDED = {
    "playerId": FREE,
    "type": "ADD",
    "fromTeamId": 0,
    "toTeamId": TEAM_ID,
    "fromLineupSlotId": -1,
    "toLineupSlotId": BENCH,
}
DROPPED = {
    "playerId": HELD,
    "type": "DROP",
    "fromTeamId": TEAM_ID,
    "toTeamId": 0,
    "fromLineupSlotId": RUNNING_BACK,
    "toLineupSlotId": -1,
}


async def test_an_add_drop_goes_as_one_free_agent_transaction() -> None:
    body = await sent(RosterMove(add=FREE, drop=HELD, drop_from_slot_id=RUNNING_BACK))

    assert body == {
        "isLeagueManager": False,
        "teamId": TEAM_ID,
        "memberId": MEMBER_ID,
        "type": "FREEAGENT",
        "executionType": "EXECUTE",
        "scoringPeriodId": 6,
        "items": [ADDED, DROPPED],
    }


async def test_a_drop_alone_goes_as_a_roster_transaction() -> None:
    body = await sent(RosterMove(add=None, drop=HELD, drop_from_slot_id=RUNNING_BACK))

    assert (body["type"], body["items"]) == ("ROSTER", [DROPPED])


async def test_an_add_alone_goes_as_a_free_agent_transaction() -> None:
    body = await sent(RosterMove(add=FREE, drop=None, drop_from_slot_id=None))

    assert (body["type"], body["items"]) == ("FREEAGENT", [ADDED])


async def test_a_claim_carries_its_bid_and_its_drop() -> None:
    body = await sent(
        RosterMove(add=FREE, drop=HELD, drop_from_slot_id=RUNNING_BACK), bid=7
    )

    assert (body["type"], body["bidAmount"], body["items"]) == (
        "WAIVER",
        7,
        [ADDED, DROPPED],
    )


async def test_a_status_espn_counts_as_a_failure_is_a_refusal_not_an_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": FILED, "status": "FAILED_ROSTERLIMIT"})

    http = build_client(handler, clock=FakeClock())
    try:
        with pytest.raises(EspnStatusError) as refused:
            await write_roster_move(
                http,
                season=SEASON,
                league_id=LEAGUE_ID,
                team_id=TEAM_ID,
                scoring_period=6,
                member_id=MEMBER_ID,
                move=RosterMove(add=FREE, drop=None, drop_from_slot_id=None),
            )
    finally:
        await http.aclose()

    assert refused.value.detail == "ESPN filed the write FAILED_ROSTERLIMIT"


FIRST = "a0000000-0000-4000-8000-000000000001"
SECOND = "a0000000-0000-4000-8000-000000000002"
THEIRS = "a0000000-0000-4000-8000-000000000003"


def claim_body(transaction_id: str, *, team_id: int = TEAM_ID) -> dict[str, object]:
    return {
        "id": transaction_id,
        "type": "WAIVER",
        "status": "PENDING",
        "executionType": "EXECUTE",
        "teamId": team_id,
        "memberId": MEMBER_ID,
        "scoringPeriodId": 6,
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": 1792126370371,
        "items": [],
    }


def pending(*claims: dict[str, object]) -> MockHandler:
    return lambda request: httpx.Response(
        200, json={"pendingTransactions": list(claims), "teams": []}
    )


async def order(handler: MockHandler, transaction_ids: list[str]) -> None:
    http = build_client(handler, clock=FakeClock())
    try:
        await check_claim_order(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            transaction_ids=transaction_ids,
        )
    finally:
        await http.aclose()


async def test_an_order_naming_each_of_the_team_s_claims_once_passes() -> None:
    claims = pending(
        claim_body(FIRST), claim_body(SECOND), claim_body(THEIRS, team_id=1)
    )

    await order(claims, [SECOND, FIRST])


async def test_an_order_leaving_a_claim_out_is_refused() -> None:
    with pytest.raises(ValueError, match=f"leaves out \\['{SECOND}'\\]"):
        await order(pending(claim_body(FIRST), claim_body(SECOND)), [FIRST])


async def test_an_order_naming_a_claim_not_the_team_s_or_twice_is_refused() -> None:
    claims = pending(claim_body(FIRST), claim_body(THEIRS, team_id=1))

    with pytest.raises(ValueError, match="not a pending claim of this team"):
        await order(claims, [FIRST, THEIRS])
    with pytest.raises(ValueError, match="named twice"):
        await order(claims, [FIRST, FIRST])


async def posted(write: Callable[[EspnHttpClient], Awaitable[object]]) -> httpx.Request:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": FILED, "status": "CANCELED"})

    http = build_client(handler, clock=FakeClock())
    try:
        await write(http)
    finally:
        await http.aclose()
    (request,) = seen
    assert request.method == "POST"
    assert request.url.host == "lm-api-writes.fantasy.espn.com"
    return request


async def test_a_claim_is_withdrawn_by_naming_it_with_a_cancelling_run() -> None:
    request = await posted(
        lambda http: cancel_waiver_claim(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            scoring_period=6,
            member_id=MEMBER_ID,
            transaction_id=FIRST,
        )
    )

    assert request.url.path.endswith(f"/leagues/{LEAGUE_ID}/transactions/")
    sent = json.loads(request.content)
    assert (sent["type"], sent["executionType"], sent["relatedTransactionId"]) == (
        "WAIVER",
        "CANCEL",
        FIRST,
    )
    assert sent["items"] == []


async def test_an_order_goes_to_the_team_s_pending_claims_one_place_each() -> None:
    request = await posted(
        lambda http: write_claim_order(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            transaction_ids=[SECOND, FIRST],
        )
    )

    assert request.url.path.endswith(
        f"/leagues/{LEAGUE_ID}/teams/{TEAM_ID}/pendingTransactions"
    )
    assert json.loads(request.content) == [
        {"id": SECOND, "subOrder": 1},
        {"id": FIRST, "subOrder": 2},
    ]
