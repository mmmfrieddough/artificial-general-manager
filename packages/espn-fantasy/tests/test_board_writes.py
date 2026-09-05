"""What a board write sends, and what ESPN's answer to it meant."""

import json

import httpx
import pytest
from conftest import FakeCache, FakeClock, build_client
from espn_fantasy import (
    BoardWriteRefusal,
    classify_board_write_refusal,
    read_draft_board,
    write_draft_board,
)
from espn_fantasy.transport import (
    EspnErrorEnvelope,
    EspnStatusError,
    EspnUnavailableError,
)

pytestmark = pytest.mark.anyio


def stored_team(player_ids: list[int]) -> dict[str, object]:
    """ESPN's answer to an accepted write. It adds `auctionValue` itself."""
    return {
        "id": 4,
        "draftStrategy": {
            "draftList": [
                {"auctionValue": 0, "playerId": player_id} for player_id in player_ids
            ]
        },
    }


def untyped(status_code: int, message: str) -> EspnStatusError:
    return EspnStatusError(
        "draft_board", status_code, EspnErrorEnvelope((message,), None)
    )


def typed(status_code: int, error_type: str) -> EspnStatusError:
    return EspnStatusError(
        "draft_board", status_code, EspnErrorEnvelope(("refused",), error_type)
    )


def test_the_two_closing_conditions_share_a_status_and_stay_distinct() -> None:
    assert (
        classify_board_write_refusal(typed(409, "DRAFT_ALREADY_INPROGRESS"))
        is BoardWriteRefusal.DRAFT_IN_PROGRESS
    )
    assert (
        classify_board_write_refusal(typed(409, "DRAFT_ALREADY_COMPLETE"))
        is BoardWriteRefusal.DRAFT_COMPLETE
    )


def test_ownership_and_a_missing_address_are_told_apart() -> None:
    assert (
        classify_board_write_refusal(typed(401, "AUTH_UNAUTHORIZED_FOR_TEAM"))
        is BoardWriteRefusal.NOT_TEAM_OWNER
    )
    assert (
        classify_board_write_refusal(typed(404, "GENERAL_NOT_FOUND"))
        is BoardWriteRefusal.NOT_FOUND
    )


def test_every_bad_list_is_one_refusal() -> None:
    assert (
        classify_board_write_refusal(typed(400, "PLAYER_NOT_FOUND_PLAYERPOOL"))
        is BoardWriteRefusal.REJECTED_BOARD
    )
    assert (
        classify_board_write_refusal(typed(400, "DRAFTSTRATEGY_PLAYERLIST_DUPLICATE"))
        is BoardWriteRefusal.REJECTED_BOARD
    )


def test_an_envelope_with_no_details_falls_back_to_the_status() -> None:
    assert (
        classify_board_write_refusal(untyped(400, "Invalid Input."))
        is BoardWriteRefusal.REJECTED_BOARD
    )


def test_an_untyped_conflict_is_not_guessed_at() -> None:
    assert (
        classify_board_write_refusal(untyped(409, "Conflict"))
        is BoardWriteRefusal.UNCLASSIFIED
    )


def test_an_untyped_authorization_failure_is_not_read_as_ownership() -> None:
    assert (
        classify_board_write_refusal(untyped(401, "Not authorized."))
        is BoardWriteRefusal.UNCLASSIFIED
    )


def test_a_refusal_espn_did_not_write_borrows_nothing_from_its_status() -> None:
    edge_refusal = EspnStatusError("draft_board", 400, None)
    assert classify_board_write_refusal(edge_refusal) is BoardWriteRefusal.UNCLASSIFIED


def test_an_unrecognized_type_is_reported_rather_than_mapped_by_status() -> None:
    assert (
        classify_board_write_refusal(typed(400, "SOMETHING_ESPN_ADDED_LATER"))
        is BoardWriteRefusal.UNCLASSIFIED
    )


async def test_the_board_reaches_the_writes_host_with_the_strategy_fields_cleared() -> (
    None
):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=stored_team([16800, -16007]))

    http = build_client(handler, clock=FakeClock())
    try:
        await write_draft_board(
            http, season=2026, league_id=9998887, team_id=4, player_ids=[16800, -16007]
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert request.method == "POST"
    assert request.url.host == "lm-api-writes.fantasy.espn.com"
    assert "/seasons/2026/segments/0/leagues/9998887/teams/4" in request.url.path
    assert json.loads(request.content) == {
        "draftStrategy": {
            "draftList": [{"playerId": 16800}, {"playerId": -16007}],
            "positionStrategy": [],
            "roundStrategy": [],
        }
    }


async def test_the_board_comes_back_as_espn_reports_it_rather_than_as_sent() -> None:
    http = build_client(
        lambda request: httpx.Response(200, json=stored_team([16800, 4429205])),
        clock=FakeClock(),
    )
    try:
        stored = await write_draft_board(
            http, season=2026, league_id=9998887, team_id=4, player_ids=[4429205, 16800]
        )
    finally:
        await http.aclose()

    assert stored == (16800, 4429205)


async def test_a_refused_write_yields_no_board_at_all() -> None:
    refusal = {
        "messages": ["Draft is already in complete."],
        "details": [{"message": "…", "type": "DRAFT_ALREADY_COMPLETE"}],
    }
    http = build_client(
        lambda request: httpx.Response(409, json=refusal), clock=FakeClock()
    )
    try:
        # The refusal body omits the object a caller would read state from, so
        # anything that returned rather than raising would report it cleared.
        with pytest.raises(EspnStatusError) as raised:
            await write_draft_board(
                http, season=2026, league_id=9998887, team_id=4, player_ids=[16800]
            )
    finally:
        await http.aclose()

    assert (
        classify_board_write_refusal(raised.value) is BoardWriteRefusal.DRAFT_COMPLETE
    )


@pytest.mark.parametrize("answer", [{"id": 4}, {"id": 4, "draftStrategy": {}}])
async def test_a_success_whose_body_cannot_be_read_is_not_reported_as_stored(
    answer: dict[str, object],
) -> None:
    http = build_client(
        lambda request: httpx.Response(200, json=answer), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await write_draft_board(
                http, season=2026, league_id=9998887, team_id=4, player_ids=[16800]
            )
    finally:
        await http.aclose()


async def test_a_board_read_as_another_account_is_empty_rather_than_missing() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": 1, "draftStrategy": {}})

    http = build_client(handler, clock=FakeClock())
    try:
        assert (
            await read_draft_board(http, season=2026, league_id=9998887, team_id=1)
            == ()
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.host == "lm-api-reads.fantasy.espn.com"
    assert request.url.params.get("view") == "mTeam"


async def test_a_board_read_before_one_exists_is_empty_rather_than_unreadable() -> None:
    """ESPN omits `draftStrategy` outright until a board has been written, so
    this is the shape every installation's first draft reads.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": 4, "isActive": True})

    http = build_client(handler, clock=FakeClock())
    try:
        assert (
            await read_draft_board(http, season=2026, league_id=9998887, team_id=4)
            == ()
        )
    finally:
        await http.aclose()


async def test_a_write_drops_a_board_it_may_have_replaced() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "lm-api-writes.fantasy.espn.com":
            # Whether this one landed is unknown, which is exactly when a
            # board cached before it would be read as though it had not.
            return httpx.Response(500)
        return httpx.Response(200, json=stored_team([16800]))

    clock = FakeClock()
    cache = FakeCache(clock.monotonic)
    http = build_client(handler, clock=clock, cache=cache)
    try:
        await read_draft_board(http, season=2026, league_id=9998887, team_id=4)
        assert cache.documents

        with pytest.raises(EspnUnavailableError):
            await write_draft_board(
                http, season=2026, league_id=9998887, team_id=4, player_ids=[4429205]
            )
    finally:
        await http.aclose()

    assert cache.documents == {}
