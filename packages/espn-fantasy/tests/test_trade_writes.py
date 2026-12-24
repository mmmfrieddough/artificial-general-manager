"""What a trade action puts on the wire, and what it would move to send it."""

import json
from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from conftest import FakeClock, MockHandler, build_client
from espn_fantasy import (
    TradeAnswer,
    TradeItem,
    TradeWriteRefusal,
    answer_trade,
    classify_trade_write_refusal,
    plan_drops,
    plan_trade,
    propose_trade,
)
from espn_fantasy.transport import EspnErrorEnvelope, EspnStatusError
from test_lineup_writes import roster_body

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
OTHER_TEAM_ID = 1
EASTERN = ZoneInfo("America/New_York")
MEMBER_ID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
OFFER_ID = "7ae92f06-0000-4000-8000-000000000000"

QUARTERBACK = 0
RUNNING_BACK = 2
BENCH = 20


def rosters_body(teams: dict[int, dict[int, int]]) -> dict[str, object]:
    """The league-level `mRoster` body, each player against the slot he holds."""
    return {
        "teams": [
            {
                "id": team_id,
                "roster": {
                    "entries": [
                        {
                            "playerId": player_id,
                            "lineupSlotId": slot,
                            "status": "NORMAL",
                            "injuryStatus": "NORMAL",
                            "playerPoolEntry": {
                                "id": player_id,
                                "status": "ONTEAM",
                                "onTeamId": team_id,
                                "lineupLocked": False,
                                "rosterLocked": False,
                                "tradeLocked": False,
                                "player": {
                                    "id": player_id,
                                    "fullName": f"Player {player_id}",
                                    "defaultPositionId": 2,
                                    "eligibleSlots": [
                                        QUARTERBACK,
                                        RUNNING_BACK,
                                        BENCH,
                                    ],
                                    "proTeamId": 12,
                                    "injured": False,
                                    "droppable": True,
                                    "stats": [],
                                },
                            },
                        }
                        for player_id, slot in slots.items()
                    ]
                },
            }
            for team_id, slots in teams.items()
        ]
    }


def answering(body: dict[str, object]) -> MockHandler:
    return lambda request: httpx.Response(200, json=body)


def typed(status_code: int, error_type: str, message: str) -> EspnStatusError:
    return EspnStatusError(
        "trade_propose", status_code, EspnErrorEnvelope((message,), error_type)
    )


def test_a_package_overfilling_a_position_is_named_rather_than_left_unclassified() -> (
    None
):
    # ESPN refuses this on the receiving side, so an acceptance meets it as
    # readily as an offer does, and the fix is a different package.
    assert (
        classify_trade_write_refusal(
            typed(
                409,
                "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED",
                "Too many players with default position RB (maximum 8).",
            )
        )
        is TradeWriteRefusal.ROSTER_LIMIT
    )


def test_ownership_and_a_missing_address_are_told_apart() -> None:
    assert (
        classify_trade_write_refusal(
            typed(401, "AUTH_UNAUTHORIZED_FOR_TEAM", "Not your team.")
        )
        is TradeWriteRefusal.NOT_TEAM_OWNER
    )
    assert (
        classify_trade_write_refusal(typed(404, "GENERAL_NOT_FOUND", "No."))
        is TradeWriteRefusal.NOT_FOUND
    )


def test_a_passed_deadline_is_named() -> None:
    assert (
        classify_trade_write_refusal(
            typed(409, "TRAN_TRADE_DEADLINE_PASSED", "Trade deadline has passed.")
        )
        is TradeWriteRefusal.DEADLINE_PASSED
    )


def test_a_type_this_has_no_grounds_for_is_reported_rather_than_guessed_at() -> None:
    refusal = typed(409, "TRAN_SOMETHING_ESPN_KNOWS", "Player is trade locked.")

    assert classify_trade_write_refusal(refusal) is TradeWriteRefusal.UNCLASSIFIED
    assert refusal.detail == "Player is trade locked."


async def plan(
    handler: MockHandler,
    *,
    sends: list[int],
    receives: list[int],
    drops: Sequence[int] = (),
) -> tuple[TradeItem, ...]:
    http = build_client(handler, clock=FakeClock())
    try:
        return await plan_trade(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            counterparty_team_id=OTHER_TEAM_ID,
            sends=sends,
            receives=receives,
            drops=drops,
        )
    finally:
        await http.aclose()


async def test_each_player_leaves_the_roster_actually_holding_him() -> None:
    body = answering(
        rosters_body(
            {
                TEAM_ID: {16800: RUNNING_BACK, 4429205: BENCH},
                OTHER_TEAM_ID: {3139477: QUARTERBACK},
            }
        )
    )

    items = await plan(body, sends=[16800], receives=[3139477])

    assert items == (
        TradeItem(
            player_id=16800,
            from_team_id=TEAM_ID,
            to_team_id=OTHER_TEAM_ID,
            from_lineup_slot_id=RUNNING_BACK,
        ),
        TradeItem(
            player_id=3139477,
            from_team_id=OTHER_TEAM_ID,
            to_team_id=TEAM_ID,
            from_lineup_slot_id=QUARTERBACK,
        ),
    )


async def test_a_player_named_on_the_wrong_side_is_refused_rather_than_offered() -> (
    None
):
    # Offering a player the other team holds as though he were yours is an
    # offer ESPN would answer, for an exchange nobody described.
    body = answering(
        rosters_body(
            {TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {3139477: QUARTERBACK}}
        )
    )

    with pytest.raises(
        ValueError, match=f"team {TEAM_ID} is not holding player 3139477"
    ):
        await plan(body, sends=[3139477], receives=[])


async def test_a_player_nobody_in_the_trade_holds_is_refused() -> None:
    body = answering(
        rosters_body(
            {TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {3139477: QUARTERBACK}}
        )
    )

    with pytest.raises(ValueError, match="is not holding player 4429205"):
        await plan(body, sends=[], receives=[4429205])


async def test_a_drop_leaves_the_proposer_s_own_roster_from_the_slot_he_holds() -> None:
    body = answering(
        rosters_body(
            {
                TEAM_ID: {16800: RUNNING_BACK, 4429205: BENCH},
                OTHER_TEAM_ID: {3139477: QUARTERBACK},
            }
        )
    )

    items = await plan(body, sends=[], receives=[3139477], drops=[4429205])

    assert items[-1] == TradeItem(
        player_id=4429205,
        from_team_id=TEAM_ID,
        to_team_id=-1,
        from_lineup_slot_id=BENCH,
    )
    assert items[-1].action == "DROP"


async def test_a_drop_of_a_player_the_proposer_does_not_hold_is_refused() -> None:
    body = answering(
        rosters_body(
            {TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {3139477: QUARTERBACK}}
        )
    )

    with pytest.raises(
        ValueError, match=f"team {TEAM_ID} is not holding player 3139477"
    ):
        await plan(body, sends=[16800], receives=[], drops=[3139477])


async def test_a_player_both_sent_and_dropped_is_refused() -> None:
    body = answering(
        rosters_body(
            {TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {3139477: QUARTERBACK}}
        )
    )

    with pytest.raises(ValueError, match="named twice"):
        await plan(body, sends=[16800], receives=[3139477], drops=[16800])


async def test_drops_alone_are_not_a_trade() -> None:
    body = answering(rosters_body({TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {}}))

    with pytest.raises(ValueError, match="at least one player"):
        await plan(body, sends=[], receives=[], drops=[16800])


async def test_an_exchange_moving_nobody_is_refused() -> None:
    body = answering(rosters_body({TEAM_ID: {}, OTHER_TEAM_ID: {}}))

    with pytest.raises(ValueError, match="at least one player"):
        await plan(body, sends=[], receives=[])


async def test_the_offer_reaches_the_writes_host_as_one_item_per_player() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": OFFER_ID, "status": "PENDING"})

    http = build_client(handler, clock=FakeClock())
    try:
        filed = await propose_trade(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            counterparty_team_id=OTHER_TEAM_ID,
            scoring_period=5,
            member_id=MEMBER_ID,
            items=[
                TradeItem(
                    player_id=16800,
                    from_team_id=TEAM_ID,
                    to_team_id=OTHER_TEAM_ID,
                    from_lineup_slot_id=RUNNING_BACK,
                )
            ],
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert filed == OFFER_ID
    assert request.method == "POST"
    assert request.url.host == "lm-api-writes.fantasy.espn.com"
    assert request.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert json.loads(request.content) == {
        "isLeagueManager": False,
        "teamId": TEAM_ID,
        "memberId": MEMBER_ID,
        "type": "TRADE_PROPOSAL",
        "executionType": "EXECUTE",
        "scoringPeriodId": 5,
        "items": [
            {
                "playerId": 16800,
                "type": "TRADE",
                "fromTeamId": TEAM_ID,
                "toTeamId": OTHER_TEAM_ID,
                "fromLineupSlotId": RUNNING_BACK,
                "toLineupSlotId": BENCH,
            }
        ],
    }


async def answered(
    action: TradeAnswer,
    *,
    body: dict[str, object],
    drops: tuple[TradeItem, ...] = (),
) -> tuple[httpx.Request, str | None]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    http = build_client(handler, clock=FakeClock())
    try:
        filed = await answer_trade(
            http,
            action=action,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            scoring_period=5,
            member_id=MEMBER_ID,
            transaction_id=OFFER_ID,
            drops=drops,
        )
    finally:
        await http.aclose()
    (request,) = seen
    return request, filed


async def test_an_answer_names_the_offer_through_the_related_field() -> None:
    # ESPN answers a write naming the offer through `id` with a not-found for
    # an id it read as null, so the field is the whole of the action.
    for action in ("accept", "cancel", "reject"):
        request, _ = await answered(action, body={"id": "answer", "status": "PENDING"})

        sent = json.loads(request.content)
        assert sent["relatedTransactionId"] == OFFER_ID
        assert "id" not in sent
        assert sent["items"] == []


async def test_withdrawing_sends_the_proposal_s_own_type_and_a_cancelling_run() -> None:
    request, _ = await answered("cancel", body={"id": "answer", "status": "CANCELED"})

    sent = json.loads(request.content)
    assert sent["type"] == "TRADE_PROPOSAL"
    assert sent["executionType"] == "CANCEL"


async def test_accepting_and_declining_each_send_their_own_type() -> None:
    accepting, _ = await answered("accept", body={"id": "answer"})
    declining, _ = await answered("reject", body={"id": "answer"})

    assert json.loads(accepting.content)["type"] == "TRADE_ACCEPT"
    assert json.loads(declining.content)["type"] == "TRADE_DECLINE"


async def test_a_decline_says_nothing_to_the_counterparty() -> None:
    # ESPN accepts a comment on a decline, which reaches the other manager as
    # free prose. Nothing here composes one, so nothing here can assert
    # something the agent does not know.
    declining, _ = await answered("reject", body={"id": "answer"})

    assert "comment" not in json.loads(declining.content)


async def test_a_player_named_twice_would_go_out_as_two_items_and_is_refused() -> None:
    body = answering(
        rosters_body(
            {TEAM_ID: {16800: RUNNING_BACK}, OTHER_TEAM_ID: {3139477: QUARTERBACK}}
        )
    )

    with pytest.raises(ValueError, match="named twice"):
        await plan(body, sends=[16800, 16800], receives=[])


async def test_an_answer_naming_no_transaction_is_still_a_write_that_landed() -> None:
    # A trade record is readable from the pending view under an id this never
    # saw, so reporting the outcome unknown would send the agent reconciling a
    # write ESPN took and acknowledged.
    _, filed = await answered("accept", body={"status": "PENDING"})

    assert filed is None


async def test_a_status_espn_counts_as_a_failure_is_a_refusal_not_an_unknown() -> None:
    with pytest.raises(EspnStatusError) as refused:
        await answered(
            "accept", body={"id": "answer", "status": "FAILED_INVALIDPLAYER"}
        )

    assert refused.value.detail == "ESPN filed the write FAILED_INVALIDPLAYER"


async def test_an_acceptance_carries_the_accepting_side_s_drop() -> None:
    http = build_client(
        answering(roster_body({16800: RUNNING_BACK, 4429205: BENCH})),
        clock=FakeClock(),
    )
    try:
        drops = await plan_drops(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            drops=[4429205],
        )
    finally:
        await http.aclose()

    request, _ = await answered("accept", body={"id": "answer"}, drops=drops)

    assert json.loads(request.content)["items"] == [
        {
            "playerId": 4429205,
            "type": "DROP",
            "fromTeamId": TEAM_ID,
            "toTeamId": -1,
            "fromLineupSlotId": BENCH,
            "toLineupSlotId": -1,
        }
    ]


async def test_an_expiry_goes_as_epoch_milliseconds() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": OFFER_ID, "status": "PENDING"})

    http = build_client(handler, clock=FakeClock())
    try:
        await propose_trade(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            counterparty_team_id=OTHER_TEAM_ID,
            scoring_period=5,
            member_id=MEMBER_ID,
            items=[
                TradeItem(
                    player_id=16800,
                    from_team_id=TEAM_ID,
                    to_team_id=OTHER_TEAM_ID,
                    from_lineup_slot_id=RUNNING_BACK,
                )
            ],
            expires_at=datetime(2026, 12, 19, 13, 50, 0, 255000, tzinfo=EASTERN),
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert json.loads(request.content)["expirationDate"] == 1797706200255
