"""The service failing in a way that stops it polling, or starting too loudly."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import EspnHttpClient
from fantasy_events import serve
from fantasy_events.events import Event
from fantasy_state import (
    OBSERVATIONS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    STATE_PATH_VARIABLE,
)

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
EXISTING = "006e2049-fae1-4a9d-ad4b-725b7e0c6d54"
NEW = "bb95c842-0000-4000-8000-000000000001"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def transaction(transaction_id: str) -> dict[str, Any]:
    return {
        "id": transaction_id,
        "type": "WAIVER",
        "status": "EXECUTED",
        "executionType": "EXECUTE",
        "teamId": 1,
        "memberId": "{SWID}",
        "bidAmount": 0,
        "isLeagueManager": False,
        "scoringPeriodId": 3,
        "proposedDate": 1787292996379,
        "items": [],
    }


def league_body() -> dict[str, Any]:
    return {
        "id": LEAGUE_ID,
        "scoringPeriodId": 3,
        "seasonId": SEASON,
        "status": {
            "currentMatchupPeriod": 3,
            "finalScoringPeriod": 17,
            "firstScoringPeriod": 1,
            "isActive": True,
            "isWaiverOrderEdited": False,
            "transactionScoringPeriod": 3,
            "waiverLastExecutionDate": 1787209249760,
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
                "id": 1,
                "abbrev": "JST",
                "name": "John's Supreme Team",
                "owners": [],
                "playoffSeed": 1,
                "waiverRank": 1,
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
        ]
    }


def league(history: list[str]) -> Callable[[], EspnHttpClient]:
    def handle(request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        if "mTeam" in views:
            return httpx.Response(200, json=teams_body())
        if "mPendingTransactions" in views:
            return httpx.Response(200, json={"pendingTransactions": []})
        if "mTransactions2" in views:
            return httpx.Response(
                200,
                json={"transactions": [transaction(one) for one in history]},
            )
        return httpx.Response(200, json=league_body())

    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="S2"),
            transport=httpx.MockTransport(handle),
            telemetry=lambda record: None,
        )

    return connect


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": 1})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(
        OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "observations.sqlite3")
    )
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))


@pytest.mark.usefixtures("configured")
async def test_a_first_poll_announces_nothing_it_merely_found_there() -> None:
    # The history read returns the whole season every time, so a restart that
    # treats it as new tells the owner about every transaction they have made.
    announced: list[Event] = []

    await serve(connect=league([EXISTING]), deliver=announced.append, once=True)

    assert announced == []


async def test_a_deployment_with_no_league_yet_waits_instead_of_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The host installs this service before the owner has connected anything.
    # A run that exits there is restarted until systemd gives up on the unit,
    # and nothing polls again.
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "absent.json"))
    monkeypatch.setenv(
        OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "observations.sqlite3")
    )
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))

    await serve(once=True)
