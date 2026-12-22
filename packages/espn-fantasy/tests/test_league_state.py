"""A league read that kept a member's login id, read a view ESPN ignored as an
empty league, or cut the waiver list short would leave the record wrong with
nothing noticing."""

import json
from typing import Any

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy.league_state import (
    POOL_LIMIT,
    parse_league_state,
    parse_matchup_scores,
    parse_roster_entries,
    parse_waiver_pool,
    read_league_state,
    read_roster_entries,
)
from espn_fantasy.transport import EspnUnreadableError

pytestmark = pytest.mark.anyio


MOVE: dict[str, Any] = {
    "id": "a1",
    "type": "ROSTER",
    "status": "EXECUTED",
    "executionType": "EXECUTE",
    "teamId": 1,
    "scoringPeriodId": 14,
    "proposedDate": 1797292800000,
    "bidAmount": 0,
    "isLeagueManager": False,
    "items": [
        {
            "playerId": 4262921,
            "type": "LINEUP",
            "fromTeamId": 0,
            "toTeamId": 0,
            "fromLineupSlotId": 20,
            "toLineupSlotId": 2,
        }
    ],
}
"""A lineup change, as the history lists it."""


def league(**changes: Any) -> dict[str, Any]:
    """A league answering its settings, teams, transactions, and pending views."""
    return {
        "scoringPeriodId": 14,
        "settings": {"name": "League", "scoringSettings": {"scoringItems": []}},
        "status": {"firstScoringPeriod": 1, "waiverLastExecutionDate": 1},
        "members": [{"id": SWID, "firstName": "John", "lastName": "Smith"}],
        "teams": [
            {
                "id": 1,
                "name": "John's Supreme Team",
                "waiverRank": 3,
                "owners": [SWID],
                "primaryOwner": SWID,
                "draftStrategy": {"draftList": [4262921]},
                "watchList": [4262921],
                "logo": "https://example.invalid/logo.png",
                "logoType": "CUSTOM_VALID",
            }
        ],
        "transactions": [{**MOVE, "memberId": SWID}],
        "pendingTransactions": [
            {"id": "p1", "type": "TRADE_PROPOSAL", "teamId": 2, "memberId": SWID}
        ],
        **changes,
    }


def test_the_state_keeps_who_owns_each_team_and_who_filed_each_move() -> None:
    state = parse_league_state(league())

    assert state.scoring_period == 14
    assert state.teams == {
        1: {
            "id": 1,
            "name": "John's Supreme Team",
            "waiverRank": 3,
            "owners": [SWID],
            "primaryOwner": SWID,
        }
    }
    assert state.managers == {1: ("John Smith",)}
    assert state.moves == {"a1": {**MOVE, "memberId": SWID}}
    assert state.pending == {
        "p1": {"id": "p1", "type": "TRADE_PROPOSAL", "teamId": 2, "memberId": SWID}
    }


def test_a_period_with_no_moves_answers_without_them() -> None:
    body = league()
    del body["transactions"], body["pendingTransactions"]

    state = parse_league_state(body)

    assert (state.moves, state.pending) == ({}, {})


@pytest.mark.parametrize(
    "unanswered",
    [
        {"settings": {"name": "League"}},
        {"teams": [{"id": 1, "name": "Team 1"}]},
    ],
)
async def test_a_view_espn_did_not_answer_is_unreadable(
    unanswered: dict[str, Any],
) -> None:
    http = build_client(
        lambda request: httpx.Response(200, json=league(**unanswered)),
        clock=FakeClock(),
    )

    with pytest.raises(EspnUnreadableError):
        await read_league_state(http, season=2026, league_id=1)


async def test_the_state_is_one_read_of_five_views() -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json=league())

    await read_league_state(
        build_client(answer, clock=FakeClock()), season=2026, league_id=1
    )

    (request,) = asked
    assert request.url.params.get_list("view") == [
        "mSettings",
        "mTeam",
        "mStandings",
        "mTransactions2",
        "mPendingTransactions",
    ]


UNLOCKED = {"lineupLocked": False, "rosterLocked": False, "tradeLocked": False}


def test_a_roster_keeps_each_entry_in_player_order_and_only_what_a_move_changes() -> (
    None
):
    rosters = parse_roster_entries(
        {
            "teams": [
                {
                    "id": 1,
                    "roster": {
                        "appliedStatTotal": 112.5,
                        "entries": [
                            {
                                "playerId": 9,
                                "lineupSlotId": 2,
                                "injuryStatus": "QUESTIONABLE",
                                "pendingTransactionIds": ["p1"],
                                "playerPoolEntry": {
                                    "player": {"stats": []},
                                    "lineupLocked": True,
                                    "rosterLocked": True,
                                    "tradeLocked": False,
                                },
                            },
                            {
                                "playerId": 4,
                                "lineupSlotId": 20,
                                "playerPoolEntry": UNLOCKED,
                            },
                        ],
                    },
                }
            ]
        }
    )

    assert rosters.entries == {
        1: [{"playerId": 4, "lineupSlotId": 20}, {"playerId": 9, "lineupSlotId": 2}]
    }
    assert rosters.locks == {
        1: {"lineupLocked": [9], "rosterLocked": [9], "tradeLocked": []}
    }


async def test_rosters_are_read_through_the_matchup_view_without_its_schedule() -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        entry = {"playerId": 4, "lineupSlotId": 20, "playerPoolEntry": UNLOCKED}
        roster = {"roster": {"entries": [entry]}}
        return httpx.Response(200, json={"teams": [{"id": 1} | roster]})

    rosters = await read_roster_entries(
        build_client(answer, clock=FakeClock()), season=2026, league_id=1
    )

    assert rosters.entries == {1: [{"playerId": 4, "lineupSlotId": 20}]}
    (request,) = asked
    assert request.url.params.get_list("view") == ["mMatchup"]
    assert json.loads(request.headers["X-Fantasy-Filter"]) == {
        "schedule": {"filterMatchupPeriodIds": {"value": [0]}}
    }


def test_a_player_on_waivers_is_kept_with_when_he_clears() -> None:
    waiting = {
        "id": 3040151,
        "status": "WAIVERS",
        "waiverProcessDate": 1797408000000,
        "droppedByEliminatedTeam": False,
        "ratings": {"0": {"totalRating": 4.2}},
        "player": {"id": 3040151},
    }

    assert parse_waiver_pool({"players": [waiting]}) == {
        3040151: {
            "status": "WAIVERS",
            "waiverProcessDate": 1797408000000,
            "droppedByEliminatedTeam": False,
        }
    }


def test_a_waiver_pool_as_long_as_the_page_is_unreadable() -> None:
    """Whoever was cut off would read as having cleared waivers."""
    with pytest.raises(ValueError, match="page"):
        parse_waiver_pool({"players": [{"id": n} for n in range(POOL_LIMIT)]})


def test_a_matchup_leaves_its_sides_rosters_to_the_rosters_read() -> None:
    scores = parse_matchup_scores(
        {
            "status": {"currentMatchupPeriod": 15},
            "schedule": [
                {
                    "id": 7,
                    "matchupPeriodId": 14,
                    "home": {
                        "teamId": 1,
                        "totalPoints": 98.4,
                        "rosterForCurrentScoringPeriod": {"entries": []},
                    },
                    "away": {"teamId": 2, "totalPoints": 77.1},
                    "winner": "HOME",
                }
            ],
        }
    )

    assert scores.matchup_period == 15
    assert scores.matchups == {
        7: {
            "id": 7,
            "matchupPeriodId": 14,
            "home": {"teamId": 1, "totalPoints": 98.4},
            "away": {"teamId": 2, "totalPoints": 77.1},
            "winner": "HOME",
        }
    }
