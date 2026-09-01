"""Recording failures that leave a season's window unobserved."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from espn_fantasy import EspnCredentials, League
from espn_fantasy.league import parse_league
from espn_fantasy.transport import EspnHttpClient
from fantasy_events.recording import (
    PENDING_TRANSACTIONS,
    WEEKLY_PROJECTION,
    record_projections,
    record_waiver_state,
)
from fantasy_state import open_observations

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
CURRENT_WEEK = 4
CLAIM_ID = "bb95c842-0000-4000-8000-000000000001"
PLAYER_ID = 4362628


def league_body(*, current_week: int = CURRENT_WEEK) -> dict[str, Any]:
    return {
        "id": LEAGUE_ID,
        "scoringPeriodId": current_week,
        "seasonId": SEASON,
        "status": {
            "currentMatchupPeriod": current_week,
            "finalScoringPeriod": 17,
            "firstScoringPeriod": 1,
            "isActive": True,
            "isWaiverOrderEdited": False,
            "transactionScoringPeriod": current_week,
            "waiverLastExecutionDate": 1787209249760,
            "waiverProcessStatus": {"2026-08-19T07:00:49.760+00:00": 1},
        },
        "settings": {
            "name": "AGM Draft Test 02",
            "size": 4,
            "acquisitionSettings": {
                "acquisitionBudget": 100,
                "acquisitionLimit": -1,
                "acquisitionType": "WAIVERS_TRADITIONAL",
                "isUsingAcquisitionBudget": False,
                "matchupAcquisitionLimit": -1.0,
                "matchupLimitPerScoringPeriod": True,
                "minimumBid": 1,
                "waiverHours": 24,
                "waiverOrderReset": True,
                "waiverProcessDays": ["WEDNESDAY"],
                "waiverProcessHour": 11,
            },
            "rosterSettings": {
                "isUsingUndroppableList": True,
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "lineupSlotCounts": {"0": 1, "20": 7},
                "rosterLocktimeType": "INDIVIDUAL_GAME",
            },
            "scheduleSettings": {"playoffTeamCount": 4},
            "scoringSettings": {"scoringType": "H2H_POINTS", "scoringItems": []},
            "tradeSettings": {
                "deadlineDate": 1796230800000,
                "max": -1,
                "revisionHours": 24,
                "vetoVotesRequired": 1,
            },
        },
    }


def teams_body() -> dict[str, Any]:
    return {
        "teams": [
            {
                "id": team_id,
                "abbrev": "JST",
                "name": "John's Supreme Team",
                "owners": [],
                "playoffSeed": team_id,
                "waiverRank": team_id,
                "record": {
                    "overall": {
                        "wins": 0,
                        "losses": 0,
                        "ties": 0,
                        "pointsFor": 0.0,
                        "pointsAgainst": 0.0,
                    }
                },
            }
            for team_id in (1, 2)
        ]
    }


def claim_body() -> dict[str, Any]:
    return {
        "id": CLAIM_ID,
        "type": "WAIVER",
        "status": "PENDING",
        "executionType": "EXECUTE",
        "teamId": 1,
        "memberId": "{SWID}",
        "bidAmount": 7,
        "isLeagueManager": False,
        "scoringPeriodId": CURRENT_WEEK,
        "proposedDate": 1787292996379,
        "processDate": 1787324400000,
        "items": [],
    }


def players_body(week: int, *, points: float) -> dict[str, Any]:
    return {
        "players": [
            {
                "status": "ONTEAM",
                "onTeamId": 1,
                "lineupLocked": False,
                "rosterLocked": False,
                "tradeLocked": False,
                "player": {
                    "id": PLAYER_ID,
                    "fullName": "Ja'Marr Chase",
                    "defaultPositionId": 3,
                    "eligibleSlots": [3, 4, 5, 23, 20, 21],
                    "proTeamId": 4,
                    "injuryStatus": "ACTIVE",
                    "injured": False,
                    "stats": [
                        {
                            "id": f"11{SEASON}{week}",
                            "statSourceId": 1,
                            "statSplitTypeId": 1,
                            "externalId": f"{SEASON}{week}",
                            "scoringPeriodId": week,
                            "seasonId": SEASON,
                            "appliedTotal": points,
                            "appliedAverage": None,
                            "stats": {"42": 31.0},
                        }
                    ],
                },
            }
        ]
    }


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def build_client(handler: Callable[[httpx.Request], httpx.Response]) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="S2"),
        transport=httpx.MockTransport(handler),
        telemetry=lambda record: None,
    )


def league() -> League:
    return parse_league(league_body())


def responder(
    *, pending: list[dict[str, Any]], projection: float = 14.7
) -> tuple[list[int], Callable[[httpx.Request], httpx.Response]]:
    """A stand-in league, and the scoring periods its player reads asked for."""
    asked: list[int] = []
    history = [{**record, "type": "WAIVER_HISTORY"} for record in pending]

    def handle(request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        if "mTeam" in views:
            return httpx.Response(200, json=teams_body())
        if "mPendingTransactions" in views:
            return httpx.Response(200, json={"pendingTransactions": pending})
        if "mTransactions2" in views:
            # The history carries the same ids under its own stage token, so
            # both views describe one claim and describe it differently.
            return httpx.Response(200, json={"transactions": history})
        if "kona_player_info" in views:
            week = int(request.url.params["scoringPeriodId"])
            asked.append(week)
            return httpx.Response(200, json=players_body(week, points=projection))
        return httpx.Response(200, json=league_body())

    return asked, handle


async def test_a_poll_that_saw_nothing_move_records_nothing(tmp_path: Any) -> None:
    # Every value is read again every poll, so a reading that does not compare
    # equal to itself turns the record into a poll trace and buries the moment
    # a figure actually changed. A claim ESPN reports in both transaction views
    # is where that goes wrong first: the two payloads disagree by design.
    _, handle = responder(pending=[claim_body()])
    http = build_client(handle)
    observations = open_observations(tmp_path / "observations.sqlite3")
    try:
        first = await record_waiver_state(http, observations, league())
        second = await record_waiver_state(http, observations, league())
    finally:
        await http.aclose()

    assert first > 0
    assert second == 0


async def test_a_claim_leaving_the_pending_set_is_recorded(tmp_path: Any) -> None:
    # A claim ESPN has processed simply stops being pending. Nothing announces
    # it, and the moment it went is what the processing question turns on.
    observations = open_observations(tmp_path / "observations.sqlite3")
    for pending in ([claim_body()], []):
        _, handle = responder(pending=pending)
        http = build_client(handle)
        try:
            await record_waiver_state(http, observations, league())
        finally:
            await http.aclose()

    held = observations.history(
        kind=PENDING_TRANSACTIONS, subject=f"{SEASON}/{LEAGUE_ID}"
    )
    assert [json.loads(entry.value) for entry in held] == [[CLAIM_ID], []]


async def test_a_week_already_played_is_asked_for_again(tmp_path: Any) -> None:
    # The comparison is one week's stored projection read during that week and
    # again after it. Reading only the current week answers nothing, and the
    # read that was never made cannot be repeated later.
    asked, handle = responder(pending=[])
    http = build_client(handle)
    observations = open_observations(tmp_path / "observations.sqlite3")
    try:
        await record_projections(http, observations, league())
    finally:
        await http.aclose()

    assert asked == [1, 2, 3, 4]
    assert observations.history(
        kind=WEEKLY_PROJECTION, subject=f"{SEASON}/{LEAGUE_ID}/1/{PLAYER_ID}"
    )


async def test_a_projection_that_moved_after_its_week_is_kept_beside_the_old_one(
    tmp_path: Any,
) -> None:
    observations = open_observations(tmp_path / "observations.sqlite3")
    for points in (14.7, 9.2):
        _, handle = responder(pending=[], projection=points)
        http = build_client(handle)
        try:
            await record_projections(http, observations, league())
        finally:
            await http.aclose()

    held = observations.history(
        kind=WEEKLY_PROJECTION, subject=f"{SEASON}/{LEAGUE_ID}/1/{PLAYER_ID}"
    )
    assert [json.loads(entry.value)["points"] for entry in held] == [14.7, 9.2]
