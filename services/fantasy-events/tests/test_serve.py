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
    CREDENTIALS_PATH_VARIABLE,
    OBSERVATIONS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    STATE_PATH_VARIABLE,
    UnknownSchema,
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


def league(
    history: list[str], asked: list[str] | None = None
) -> Callable[[], EspnHttpClient]:
    """A stand-in whose transaction history the caller can grow between polls."""

    def handle(request: httpx.Request) -> httpx.Response:
        if asked is not None:
            asked.extend(request.url.params.get_list("view"))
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


def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every path this reads, including the credential file: `serve`'s default
    client resolves that one from `HOME`, and a maintainer's own is there."""
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(tmp_path / "absent-cookies.json"))
    monkeypatch.setenv(
        OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "observations.sqlite3")
    )
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": 1})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    _isolated(tmp_path, monkeypatch)


@pytest.mark.usefixtures("configured")
async def test_a_first_poll_announces_nothing_it_merely_found_there() -> None:
    # The history read returns the whole season every time, so a restart that
    # treats it as new tells the owner about every transaction they have made.
    announced: list[Event] = []

    await serve(connect=league([EXISTING]), deliver=announced.append, polls=1)

    assert announced == []


@pytest.mark.usefixtures("configured")
async def test_a_transaction_that_appeared_between_polls_reaches_delivery() -> None:
    # The whole output path: a poll finds something the last one did not, and
    # it arrives at whatever carries it to the agent.
    history = [EXISTING]
    announced: list[Event] = []

    async def add_one(_: float) -> None:
        history.append(NEW)

    await serve(
        connect=league(history),
        deliver=announced.append,
        polls=2,
        sleep=add_one,
    )

    assert [event.subject for event in announced] == [NEW]


@pytest.mark.usefixtures("configured")
async def test_a_poll_reads_the_surfaces_kept_for_the_record_as_well() -> None:
    # Three of the four reads feed nothing here; they are the league's waiver
    # state going into the record under the cache. Nothing consumes their
    # results, so without this a tidy-up drops them and the season's waiver
    # window stops accumulating with no failure anywhere.
    asked: list[str] = []

    await serve(connect=league([EXISTING], asked), polls=1)

    assert set(asked) == {
        "mTransactions2",
        "mSettings",
        "mTeam",
        "mPendingTransactions",
    }


async def test_a_deployment_with_no_league_yet_waits_instead_of_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The host installs this service before the owner has connected anything.
    # A run that exits there is restarted until systemd gives up on the unit,
    # and nothing polls again.
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "absent.json"))
    _isolated(tmp_path, monkeypatch)

    await serve(polls=1)


@pytest.mark.usefixtures("configured")
async def test_a_state_file_this_build_cannot_open_costs_a_poll_not_the_process(
    tmp_path: Path,
) -> None:
    # Composing the client before the loop would put this outside the handler,
    # and systemd stops restarting a unit that fails five times in ten seconds.
    def refuse() -> EspnHttpClient:
        raise UnknownSchema("state schema version 9")

    await serve(connect=refuse, polls=1)
