"""What a lineup write sends, and what it would have moved to send it."""

import json

import httpx
import pytest
from conftest import FakeCache, FakeClock, MockHandler, build_client
from espn_fantasy import (
    LineupMove,
    LineupWriteRefusal,
    classify_lineup_write_refusal,
    plan_lineup_change,
    plan_slot_moves,
    read_roster,
    write_lineup,
)
from espn_fantasy.transport import (
    EspnErrorEnvelope,
    EspnStatusError,
    EspnUnavailableError,
)

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
MEMBER_ID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"

QUARTERBACK = 0
RUNNING_BACK = 2
BENCH = 20
INJURED_RESERVE = 21


def roster_body(slots: dict[int, int]) -> dict[str, object]:
    """One team's `mRoster` body, each player against the slot he holds."""
    return {
        "id": TEAM_ID,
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
                        "onTeamId": TEAM_ID,
                        "lineupLocked": False,
                        "rosterLocked": False,
                        "tradeLocked": False,
                        "player": {
                            "id": player_id,
                            "fullName": f"Player {player_id}",
                            "defaultPositionId": 2,
                            "eligibleSlots": [QUARTERBACK, RUNNING_BACK, BENCH],
                            "proTeamId": 12,
                            "injured": False,
                            "stats": [],
                        },
                    },
                }
                for player_id, slot in slots.items()
            ]
        },
    }


def typed(status_code: int, error_type: str, message: str) -> EspnStatusError:
    return EspnStatusError(
        "lineup_write", status_code, EspnErrorEnvelope((message,), error_type)
    )


def test_an_over_seated_slot_is_the_one_condition_espn_s_client_enumerates() -> None:
    assert (
        classify_lineup_write_refusal(
            typed(400, "TRAN_ROSTER_SLOT_LIMIT_EXCEEDED", "Too many at RB.")
        )
        is LineupWriteRefusal.SLOT_FULL
    )


def test_a_roster_over_a_position_limit_is_named_apart_from_a_full_slot() -> None:
    assert (
        classify_lineup_write_refusal(
            typed(
                409,
                "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED",
                "Too many players with default position RB (maximum 5).",
            )
        )
        is LineupWriteRefusal.OVER_POSITION_LIMIT
    )


def test_ownership_and_a_missing_address_are_told_apart() -> None:
    assert (
        classify_lineup_write_refusal(
            typed(401, "AUTH_UNAUTHORIZED_FOR_TEAM", "Not your team.")
        )
        is LineupWriteRefusal.NOT_TEAM_OWNER
    )
    assert (
        classify_lineup_write_refusal(typed(404, "GENERAL_NOT_FOUND", "No."))
        is LineupWriteRefusal.NOT_FOUND
    )


def test_a_type_this_has_no_grounds_for_is_reported_rather_than_guessed_at() -> None:
    refusal = typed(409, "TRAN_SOMETHING_ESPN_KNOWS", "Player is locked.")

    assert classify_lineup_write_refusal(refusal) is LineupWriteRefusal.UNCLASSIFIED
    assert refusal.detail == "Player is locked."


async def test_the_change_reaches_the_writes_host_as_one_item_per_player_moved() -> (
    None
):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "bb95c842", "type": "ROSTER"})

    http = build_client(handler, clock=FakeClock())
    try:
        filed = await write_lineup(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            scoring_period=5,
            member_id=MEMBER_ID,
            moves=[LineupMove(player_id=16800, from_slot_id=BENCH, to_slot_id=2)],
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert filed == "bb95c842"
    assert request.method == "POST"
    assert request.url.host == "lm-api-writes.fantasy.espn.com"
    assert request.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert json.loads(request.content) == {
        "isLeagueManager": False,
        "teamId": TEAM_ID,
        "memberId": MEMBER_ID,
        "type": "ROSTER",
        "executionType": "EXECUTE",
        "scoringPeriodId": 5,
        "items": [
            {
                "playerId": 16800,
                "type": "LINEUP",
                "fromLineupSlotId": BENCH,
                "toLineupSlotId": 2,
            }
        ],
    }


async def test_an_answer_naming_no_transaction_leaves_the_outcome_unknown() -> None:
    # A body that omits what a consumer would read it by is what a rejected
    # write has been seen returning, so accepting it reports a success.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"messages": []})

    http = build_client(handler, clock=FakeClock())
    try:
        with pytest.raises(EspnUnavailableError):
            await write_lineup(
                http,
                season=SEASON,
                league_id=LEAGUE_ID,
                team_id=TEAM_ID,
                scoring_period=5,
                member_id=MEMBER_ID,
                moves=[LineupMove(player_id=16800, from_slot_id=BENCH, to_slot_id=2)],
            )
    finally:
        await http.aclose()


async def plan(
    handler: MockHandler, placements: dict[int, int]
) -> tuple[LineupMove, ...]:
    http = build_client(handler, clock=FakeClock())
    try:
        return await plan_lineup_change(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            placements=placements,
        )
    finally:
        await http.aclose()


def answering(body: dict[str, object]) -> MockHandler:
    return lambda request: httpx.Response(200, json=body)


async def test_a_player_the_lineup_omits_is_benched_and_one_already_placed_is_not() -> (
    None
):
    # Sending an item for a player already where he is asked to be would move
    # nobody and still ask ESPN to revalidate him.
    body = answering(
        roster_body({16800: RUNNING_BACK, 4429205: BENCH, 3139477: QUARTERBACK})
    )

    moves = await plan(body, {16800: RUNNING_BACK, 4429205: QUARTERBACK})

    assert set(moves) == {
        LineupMove(player_id=3139477, from_slot_id=QUARTERBACK, to_slot_id=BENCH),
        LineupMove(player_id=4429205, from_slot_id=BENCH, to_slot_id=QUARTERBACK),
    }


async def test_a_lineup_already_set_moves_nobody() -> None:
    body = answering(roster_body({16800: RUNNING_BACK, 4429205: BENCH}))

    assert await plan(body, {16800: RUNNING_BACK}) == ()


async def test_injured_reserve_is_left_where_it_is_rather_than_benched() -> None:
    # Benching a reserved player is a roster move ESPN gates on its own rules,
    # and it would go out unasked on every lineup change while he sat there.
    body = answering(roster_body({16800: RUNNING_BACK, 4429205: INJURED_RESERVE}))

    assert await plan(body, {16800: RUNNING_BACK}) == ()


async def test_placing_a_reserved_player_is_refused_rather_than_dropped() -> None:
    body = answering(roster_body({16800: RUNNING_BACK, 4429205: INJURED_RESERVE}))

    with pytest.raises(ValueError, match="injured reserve"):
        await plan(body, {16800: RUNNING_BACK, 4429205: QUARTERBACK})


async def test_a_player_this_team_does_not_hold_is_refused() -> None:
    body = answering(roster_body({16800: RUNNING_BACK}))

    with pytest.raises(ValueError, match="not on this roster"):
        await plan(body, {4429205: QUARTERBACK})


async def test_the_slot_a_player_leaves_comes_from_a_read_taken_for_this_write() -> (
    None
):
    # Each item names the slot the player is leaving, and ESPN validates the
    # change from it.
    bodies = [roster_body({16800: BENCH}), roster_body({16800: QUARTERBACK})]
    clock = FakeClock()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=bodies.pop(0))

    http = build_client(handler, clock=clock, cache=FakeCache(clock.monotonic))
    try:
        await read_roster(
            http, season=SEASON, league_id=LEAGUE_ID, team_id=TEAM_ID, max_age=600.0
        )
        clock.now += 30.0
        moves = await plan_lineup_change(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            placements={16800: RUNNING_BACK},
        )
    finally:
        await http.aclose()

    assert moves == (
        LineupMove(player_id=16800, from_slot_id=QUARTERBACK, to_slot_id=RUNNING_BACK),
    )


async def test_a_status_espn_counts_as_a_failure_is_not_read_as_acceptance() -> None:
    # ESPN's own client reads the HTTP status alone, so a refusal carried in
    # the record it answers with would come back as a change that was made.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"id": "bb95c842", "status": "FAILED_LINEUPLOCK"}
        )

    http = build_client(handler, clock=FakeClock())
    try:
        with pytest.raises(EspnUnavailableError, match="FAILED_LINEUPLOCK"):
            await write_lineup(
                http,
                season=SEASON,
                league_id=LEAGUE_ID,
                team_id=TEAM_ID,
                scoring_period=5,
                member_id=MEMBER_ID,
                moves=[LineupMove(player_id=16800, from_slot_id=BENCH, to_slot_id=2)],
            )
    finally:
        await http.aclose()


async def move(
    handler: MockHandler, destinations: dict[int, int]
) -> tuple[LineupMove, ...]:
    http = build_client(handler, clock=FakeClock())
    try:
        return await plan_slot_moves(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            team_id=TEAM_ID,
            destinations=destinations,
        )
    finally:
        await http.aclose()


async def test_a_swap_through_injured_reserve_moves_only_the_players_named() -> None:
    body = answering(
        roster_body({16800: INJURED_RESERVE, 4429205: QUARTERBACK, 3139477: BENCH})
    )

    moves = await move(body, {4429205: INJURED_RESERVE, 16800: BENCH})

    assert moves == (
        LineupMove(
            player_id=4429205, from_slot_id=QUARTERBACK, to_slot_id=INJURED_RESERVE
        ),
        LineupMove(player_id=16800, from_slot_id=INJURED_RESERVE, to_slot_id=BENCH),
    )


async def test_a_player_already_in_his_slot_is_not_sent() -> None:
    body = answering(roster_body({16800: INJURED_RESERVE, 4429205: BENCH}))

    assert await move(body, {16800: INJURED_RESERVE}) == ()


async def test_a_player_moved_off_another_roster_is_refused() -> None:
    body = answering(roster_body({16800: BENCH}))

    with pytest.raises(ValueError, match="not on this roster"):
        await move(body, {4429205: INJURED_RESERVE})
