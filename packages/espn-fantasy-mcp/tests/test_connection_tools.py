"""What the connection tools and the credential install could install, move,
echo, or fail to report."""

import io
import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server, set_credentials, set_credentials_main
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    read_credentials,
)
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
OTHER_TEAM_ID = 7
SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
SENT_S2 = "SENTESPNS2VALUE"
INSTALLED_S2 = "INSTALLEDESPNS2VALUE"
PROFILE = {"season": SEASON, "league_id": LEAGUE_ID, "team_id": TEAM_ID}
INSTALLED = {"swid": SWID, "espn_s2": INSTALLED_S2}

LEAGUE_BODY: dict[str, Any] = {
    "id": LEAGUE_ID,
    "seasonId": SEASON,
    "scoringPeriodId": 5,
    "status": {
        "currentMatchupPeriod": 3,
        "firstScoringPeriod": 1,
        "finalScoringPeriod": 17,
        "isActive": True,
    },
    "settings": {
        "name": "Synthetic",
        "size": 10,
        "scoringSettings": {
            "matchupTieRule": "NONE",
            "matchupTieRuleBy": 0,
            "playoffMatchupTieRule": "NONE",
            "playoffMatchupTieRuleBy": 0,
            "scoringType": "H2H_POINTS",
            "scoringItems": [],
        },
        "scheduleSettings": {
            "playoffTeamCount": 6,
            "playoffSeedingRule": "TOTAL_POINTS_SCORED",
            "playoffReseed": False,
            "consolationLadderDisabled": False,
            "divisions": [{"id": 0, "name": "League Standings"}],
        },
        "rosterSettings": {
            "lineupSlotCounts": {"0": 1, "20": 7},
            "positionLimits": {"1": 4},
            "lineupLocktimeType": "INDIVIDUAL_GAME",
            "rosterLocktimeType": "INDIVIDUAL_GAME",
            "isUsingUndroppableList": True,
        },
        "acquisitionSettings": {
            "acquisitionType": "WAIVERS_TRADITIONAL",
            "waiverOrderReset": True,
            "waiverHours": 24,
            "waiverProcessDays": ["WEDNESDAY"],
            "waiverProcessHour": 9,
            "isUsingAcquisitionBudget": False,
            "acquisitionBudget": 100,
            "minimumBid": 0,
            "acquisitionLimit": -1,
            "matchupAcquisitionLimit": -1,
            "matchupLimitPerScoringPeriod": False,
            "transactionLockingEnabled": False,
            "finalPlaceTransactionEligible": 0,
        },
        "tradeSettings": {
            "deadlineDate": 1788224400000,
            "max": -1,
            "revisionHours": 24,
            "vetoVotesRequired": 4,
        },
    },
}


def teams_body(owned: int | None) -> dict[str, Any]:
    """The league's teams, with the submitted `SWID` owning one of them or none."""
    return {
        "teams": [
            {
                "id": team_id,
                "name": f"Team {team_id}",
                "abbrev": f"T{team_id}",
                "owners": [SWID] if team_id == owned else ["{SOMEONE-ELSE}"],
                "record": {
                    "division": {"wins": 0, "losses": 0, "ties": 0},
                    "overall": {
                        "wins": 1,
                        "losses": 2,
                        "ties": 0,
                        "pointsFor": 100.0,
                        "pointsAgainst": 110.0,
                        "gamesBack": 0.0,
                        "streakType": "WIN",
                        "streakLength": 1,
                    },
                },
                "playoffSeed": team_id,
                "divisionId": 0,
                "waiverRank": team_id,
                "isTransactionLocked": False,
                "transactionCounter": {"acquisitionBudgetSpent": 0},
            }
            for team_id in (TEAM_ID, OTHER_TEAM_ID)
        ]
    }


type MockHandler = Callable[[httpx.Request], httpx.Response]


def fan_body(leagues: tuple[tuple[int, str, int, int], ...]) -> dict[str, Any]:
    """The account's own profile, one preference entry per league it holds."""
    return {
        "preferences": [
            {
                "typeId": 9,
                "metaData": {
                    "entry": {
                        "entryId": team_id,
                        "gameId": 1,
                        "seasonId": season,
                        "name": "Fantasy Football 2026",
                        "groups": [
                            {
                                "groupId": league_id,
                                "groupName": name,
                                "groupManager": False,
                            }
                        ],
                    }
                },
            }
            for league_id, name, team_id, season in leagues
        ]
    }


LEAGUES = ((LEAGUE_ID, "Synthetic", TEAM_ID, SEASON),)


NO_GAMES = {"id": 1, "abbrev": "ATL"}


def espn(
    *,
    owned: int | None = TEAM_ID,
    status: int = 200,
    heartbeat: int = 204,
    leagues: tuple[tuple[int, str, int, int], ...] = LEAGUES,
    seen: list[str] | None = None,
) -> MockHandler:
    """ESPN answering the surfaces a connection touches: the presence
    heartbeat, the account's profile, the league itself, and the NFL schedule
    and player pool the overview reads beside the league."""

    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request.headers["Cookie"])
        if "presence" in request.url.host:
            return httpx.Response(heartbeat)
        if "fan.api" in request.url.host:
            return httpx.Response(200, json=fan_body(leagues))
        if status != 200:
            return httpx.Response(status, json={"messages": ["denied"]})
        if request.url.params.get("view") == "proTeamSchedules_wl":
            return httpx.Response(200, json={"settings": {"proTeams": [NO_GAMES]}})
        if request.url.params.get("view") == "kona_player_info":
            return httpx.Response(200, json={"players": []})
        if f"/seasons/{SEASON}/" not in str(request.url):
            return httpx.Response(404, json={"messages": ["Not Found"]})
        if request.url.params.get("view") == "mSettings":
            return httpx.Response(200, json=LEAGUE_BODY)
        return httpx.Response(200, json=teams_body(owned))

    return handle


def client(
    credentials: Callable[[], EspnCredentials], handler: MockHandler
) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=credentials,
        policy=TransportPolicy(max_attempts=1),
        transport=httpx.MockTransport(handler),
        telemetry=lambda record: None,
    )


def build(reads: MockHandler) -> MCPServer:
    return build_server(lambda: client(read_credentials, reads))


def install(checks: MockHandler) -> dict[str, Any]:
    status = anyio.run(
        set_credentials,
        EspnCredentials(swid=SWID, espn_s2=SENT_S2),
        lambda credentials: client(lambda: credentials, checks),
    )
    return asdict(status)


def call(server: MCPServer, tool: str, **arguments: Any) -> CallToolResult:
    result = anyio.run(server.call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    return result


def structured(server: MCPServer, tool: str, **arguments: Any) -> Any:
    result = call(server, tool, **arguments)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    profile = tmp_path / "espn-profile.json"
    credentials = tmp_path / "espn-credentials.json"
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(credentials))
    return profile, credentials


@pytest.fixture
def connected(files: tuple[Path, Path]) -> tuple[Path, Path]:
    profile, credentials = files
    profile.write_text(json.dumps(PROFILE))
    credentials.write_text(json.dumps(INSTALLED))
    return profile, credentials


@pytest.mark.parametrize(
    ("profile_body", "credentials_body"),
    [(None, INSTALLED), (PROFILE, None), ({}, INSTALLED)],
    ids=["no profile", "no credentials", "a profile naming no league"],
)
def test_half_an_installation_is_not_configured(
    files: tuple[Path, Path],
    profile_body: dict[str, Any] | None,
    credentials_body: dict[str, Any] | None,
) -> None:
    # Reported as configured, the owner is asked for nothing and every ESPN
    # tool fails at whatever the missing half was for.
    for path, body in zip(files, (profile_body, credentials_body), strict=True):
        if body is not None:
            path.write_text(json.dumps(body))

    answer = structured(build(espn()), "espn_get_auth_status")

    assert answer["status"] == "not_configured"
    assert answer["league"] is None


def test_an_installed_pair_with_no_league_says_the_cookies_are_in(
    files: tuple[Path, Path],
) -> None:
    # Where setup stops between the cookies and the league, this is all the
    # next turn has to go on.
    _, credentials = files
    credentials.write_text(json.dumps(INSTALLED))

    answer = structured(build(espn()), "espn_get_auth_status")

    assert answer["status"] == "not_configured"
    assert "cookies are installed" in answer["detail"]


@pytest.mark.usefixtures("connected")
def test_a_connected_installation_reports_what_espn_answers() -> None:
    answer = structured(build(espn()), "espn_get_auth_status")

    assert answer["status"] == "valid"
    assert answer["league"]["team_name"] == f"Team {TEAM_ID}"


def test_the_default_locations_are_under_the_home_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An MCP child inherits `HOME` but not `AGM_ESPN_PROFILE` unless the server
    # declares it, so this is the environment the defaults are reached from.
    state = tmp_path / ".local" / "state" / "agm"
    state.mkdir(parents=True)
    (state / "espn-profile.json").write_text(json.dumps(PROFILE))
    (state / "espn-credentials.json").write_text(json.dumps(INSTALLED))
    monkeypatch.delenv(PROFILE_PATH_VARIABLE, raising=False)
    monkeypatch.delenv(CREDENTIALS_PATH_VARIABLE, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))

    assert structured(build(espn()), "espn_get_auth_status")["status"] == "valid"


def test_binding_records_the_team_espn_names(files: tuple[Path, Path]) -> None:
    # The team is never submitted, so a binding that recorded the wrong one
    # would answer every later read for a team the owner does not manage.
    profile, credentials = files
    server = build(espn())

    pair = install(espn())
    listed = structured(server, "espn_list_leagues")
    bound = structured(server, "espn_set_league", league_id=LEAGUE_ID)

    assert pair["status"] == "valid"
    assert listed["result"] == [
        {
            "league_id": LEAGUE_ID,
            "league_name": "Synthetic",
            "season": SEASON,
            "team_id": TEAM_ID,
            "is_commissioner": False,
        }
    ]
    assert bound["league"]["team_id"] == TEAM_ID
    assert json.loads(profile.read_text()) == {
        "season": SEASON,
        "league_id": LEAGUE_ID,
        "team_id": TEAM_ID,
    }
    assert json.loads(credentials.read_text()) == {"swid": SWID, "espn_s2": SENT_S2}


@pytest.mark.parametrize(
    ("handler", "status"),
    [
        (espn(heartbeat=401), "invalid"),
        (espn(heartbeat=500), "upstream_unavailable"),
    ],
)
def test_a_pair_espn_will_not_accept_is_not_installed(
    files: tuple[Path, Path], handler: MockHandler, status: str
) -> None:
    # An installed pair ESPN never accepted looks connected and answers nothing.
    _, credentials = files

    answer = install(handler)

    assert answer["status"] == status
    assert not credentials.exists()


def test_a_league_the_credentials_hold_no_team_in_is_refused(
    files: tuple[Path, Path],
) -> None:
    profile, credentials = files
    credentials.write_text(json.dumps(INSTALLED))

    answer = structured(build(espn()), "espn_set_league", league_id=LEAGUE_ID + 99)

    assert answer["status"] == "invalid"
    assert not profile.exists()


@pytest.mark.usefixtures("connected")
def test_a_bound_league_is_not_set_over(files: tuple[Path, Path]) -> None:
    # Moving the league the owner is bound to is a decision this tool does not
    # carry, and a pair that has gone is replaced rather than rebound.
    profile, _ = files

    with pytest.raises(ToolError, match="already bound"):
        call(build(espn()), "espn_set_league", league_id=LEAGUE_ID + 1)

    assert json.loads(profile.read_text())["league_id"] == LEAGUE_ID


def test_replacing_credentials_leaves_the_binding_alone(
    connected: tuple[Path, Path],
) -> None:
    profile, credentials = connected
    bound = profile.read_text()

    answer = install(espn())

    assert answer["status"] == "valid"
    assert json.loads(credentials.read_text()) == {"swid": SWID, "espn_s2": SENT_S2}
    assert profile.read_text() == bound


def test_replacing_credentials_refuses_a_pair_that_owns_another_team(
    connected: tuple[Path, Path],
) -> None:
    # ESPN authorizes a read on `espn_s2` alone and never checks the `SWID`, so
    # a live pair from another account passes the heartbeat happily. Only the
    # bound league says it manages a different team.
    _, credentials = connected

    answer = install(espn(owned=OTHER_TEAM_ID))

    assert answer["status"] == "invalid"
    assert json.loads(credentials.read_text())["espn_s2"] == INSTALLED_S2


@pytest.mark.parametrize(
    ("handler", "already"),
    [
        (espn(), False),
        (espn(heartbeat=401), False),
        (espn(owned=OTHER_TEAM_ID), True),
    ],
    ids=["accepted", "refused", "rejected against a bound league"],
)
def test_nothing_an_install_reports_carries_a_submitted_value(
    files: tuple[Path, Path], handler: MockHandler, already: bool
) -> None:
    # Success, refusal, and rejection all reach the owner's chat, and the
    # transcript the agent reads keeps whatever the reply carried.
    profile, credentials = files
    if already:
        profile.write_text(json.dumps(PROFILE))
        credentials.write_text(json.dumps(INSTALLED))

    reported = json.dumps(install(handler))

    assert SENT_S2 not in reported
    assert INSTALLED_S2 not in reported
    assert SWID not in reported


def test_a_read_carries_the_new_pair_without_a_restart(
    files: tuple[Path, Path],
) -> None:
    # One server, one client, and a pair that arrived after both were built: an
    # adapter holding the pair it started with reads for the old account until
    # something restarts it.
    sent: list[str] = []
    server = build(espn(seen=sent))

    install(espn())
    structured(server, "espn_set_league", league_id=LEAGUE_ID)
    overview = structured(server, "espn_get_league_overview")

    assert overview["league_id"] == LEAGUE_ID
    assert sent and set(sent) == {f"SWID={SWID}; espn_s2={SENT_S2}"}


def test_a_league_played_before_binds_to_the_current_season(
    files: tuple[Path, Path],
) -> None:
    # A league id outlives a season and the profile carries an entry per season
    # it was played. Binding an old one reads last year's rosters for good,
    # because nothing moves a binding afterwards. The fake serves this league
    # for one season only, so picking the wrong entry cannot succeed.
    profile, credentials = files
    credentials.write_text(json.dumps(INSTALLED))
    played = (
        (LEAGUE_ID, "Synthetic", TEAM_ID, SEASON - 1),
        (LEAGUE_ID, "Synthetic", TEAM_ID, SEASON),
    )

    answer = structured(
        build(espn(leagues=played)), "espn_set_league", league_id=LEAGUE_ID
    )

    assert answer["status"] == "valid"
    assert json.loads(profile.read_text())["season"] == SEASON


def test_a_pair_that_cannot_be_a_cookie_is_refused_without_naming_it(
    files: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Refused before ESPN is asked, so nothing here reaches the network.
    _, credentials = files
    pasted = f"{SENT_S2} trailing"
    monkeypatch.setattr(
        "sys.stdin", io.StringIO(json.dumps({"swid": SWID, "espn_s2": pasted}))
    )

    set_credentials_main()

    reported = capsys.readouterr().out
    assert json.loads(reported)["status"] == "malformed"
    assert SENT_S2 not in reported
    assert not credentials.exists()
