"""Player figures the agent would act on as facts they are not: a week nobody
played reported as a scoreless one, a surface read for another surface, and a
cached projection read as the one ESPN holds now.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import CACHE_SOURCE, EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    SqliteReadCache,
    connect,
    read_credentials,
)
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

type MockHandler = Callable[[httpx.Request], httpx.Response]

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
CURRENT_WEEK = 5

UNPLAYED_WEEK = {
    "id": "01401772825",
    "statSourceId": 0,
    "statSplitTypeId": 1,
    "externalId": "401772825",
    "scoringPeriodId": 7,
    "seasonId": 2025,
    "appliedTotal": 0.0,
    "appliedAverage": None,
    "stats": {},
}
SCORELESS_GAME = {
    "id": "01401772909",
    "statSourceId": 0,
    "statSplitTypeId": 1,
    "externalId": "401772909",
    "scoringPeriodId": 13,
    "seasonId": 2025,
    "appliedTotal": 0.0,
    "appliedAverage": None,
    "stats": {"58": 1.0, "156": 1.0, "210": 1.0},
}
WEEK_PROJECTION = {
    "id": "1120265",
    "statSourceId": 1,
    "statSplitTypeId": 1,
    "externalId": "20265",
    "scoringPeriodId": CURRENT_WEEK,
    "seasonId": SEASON,
    "appliedTotal": 21.56760796,
    "appliedAverage": None,
    "stats": {"24": 14.2},
}

SEASON_PROJECTION = {
    "id": "1020265",
    "statSourceId": 1,
    "statSplitTypeId": 0,
    "seasonId": SEASON,
    "appliedTotal": 365.66727684,
    "appliedAverage": None,
    "stats": {"24": 240.0},
}

LEAGUE_BODY: dict[str, Any] = {
    "id": LEAGUE_ID,
    "seasonId": SEASON,
    "scoringPeriodId": CURRENT_WEEK,
    "status": {
        "currentMatchupPeriod": CURRENT_WEEK,
        "firstScoringPeriod": 1,
        "finalScoringPeriod": 17,
        "isActive": True,
    },
    "settings": {
        "name": "Synthetic",
        "size": 10,
        "scoringSettings": {"scoringType": "H2H_POINTS", "scoringItems": []},
        "scheduleSettings": {"playoffTeamCount": 4},
        "rosterSettings": {
            "lineupSlotCounts": {"0": 1, "20": 6},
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
        },
        "tradeSettings": {
            "deadlineDate": 1788224400000,
            "max": -1,
            "revisionHours": 24,
            "vetoVotesRequired": 4,
        },
    },
}


def players_body(*stats: dict[str, Any]) -> dict[str, Any]:
    return {
        "players": [
            {
                "id": 4429795,
                "status": "ONTEAM",
                "onTeamId": 1,
                "lineupLocked": False,
                "rosterLocked": False,
                "tradeLocked": False,
                "player": {
                    "id": 4429795,
                    "fullName": "Jahmyr Gibbs",
                    "defaultPositionId": 2,
                    "eligibleSlots": [2, 3, 23, 7, 20, 21],
                    "proTeamId": 8,
                    "injuryStatus": "ACTIVE",
                    "injured": False,
                    "draftRanksByRankType": {
                        "STANDARD": {"rank": 3, "rankType": "STANDARD"},
                        "PPR": {"rank": 1, "rankType": "PPR"},
                    },
                    "stats": list(stats),
                },
            }
        ]
    }


def recorded(handler: MockHandler) -> tuple[list[httpx.Request], MockHandler]:
    """The same handler, with every request it answered kept."""
    asked: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return handler(request)

    return asked, record


def league_or_players(*stats: dict[str, Any]) -> MockHandler:
    """Answer whichever of the two reads the tool makes."""

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params["view"]
        body = LEAGUE_BODY if view == "mSettings" else players_body(*stats)
        return httpx.Response(200, json=body)

    return handler


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": TEAM_ID})
    )
    credentials = tmp_path / "espn-credentials.json"
    credentials.write_text(json.dumps({"swid": "{SWID}", "espn_s2": "SYNTHETIC"}))
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(credentials))


def server(handler: MockHandler, cache: SqliteReadCache | None = None) -> MCPServer:
    def connect_espn() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            cache=cache,
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    return build_server(connect_espn)


def read_players_tool(
    handler: MockHandler,
    arguments: Any = None,
    cache: SqliteReadCache | None = None,
) -> Any:
    result = anyio.run(
        server(handler, cache).call_tool,
        "espn_get_players",
        arguments or {"player_ids": [4429795]},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_a_week_nobody_played_reaches_the_agent_as_unknown_rather_than_zero() -> None:
    # ESPN sends a total of zero for both, and only the component count
    # separates them, so a null that flattened here would be acted on as a
    # scoreless game.
    read = read_players_tool(league_or_players(UNPLAYED_WEEK, SCORELESS_GAME))

    (player,) = read["players"]
    unplayed, scoreless = (
        line for line in player["stats"] if line["surface"]["horizon"] == "week"
    )
    assert (unplayed["points"], unplayed["component_count"]) == (None, 0)
    assert (scoreless["points"], scoreless["component_count"]) == (0.0, 3)


@pytest.mark.usefixtures("configured")
def test_each_surface_names_itself_rather_than_arriving_as_espn_own_numbers() -> None:
    # ESPN separates the four surfaces by two numeric fields, and a number the
    # agent has no decoder for is a projection and a result read as each other.
    read = read_players_tool(league_or_players(WEEK_PROJECTION, SCORELESS_GAME))

    (player,) = read["players"]
    projection, result = player["stats"]
    assert projection["surface"] == {
        "kind": "projection",
        "horizon": "week",
        "season": SEASON,
        "scoring_period": CURRENT_WEEK,
    }
    assert result["surface"]["kind"] == "actual"
    assert result["game_id"] == 401772909


@pytest.mark.usefixtures("configured")
def test_the_week_projected_is_the_one_the_league_is_on() -> None:
    # Nothing else tells the agent which week it is, and a projection for
    # another one answers the question it asked without saying so.
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    read = read_players_tool(record)

    assert read["scoring_period"] == CURRENT_WEEK
    (players_request,) = [
        request for request in asked if request.url.params["view"] != "mSettings"
    ]
    assert players_request.url.params["scoringPeriodId"] == str(CURRENT_WEEK)


@pytest.mark.usefixtures("configured")
def test_a_pool_read_names_nobody_and_still_comes_back_bounded() -> None:
    # Without this the agent has no first read: every other player tool needs
    # ids it can only get by having already read the pool.
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    read = read_players_tool(record, {"pool_statuses": ["FREEAGENT"], "limit": 3})

    assert read["scoring_period"] == CURRENT_WEEK
    (players_request,) = [
        request for request in asked if request.url.params["view"] != "mSettings"
    ]
    sent = json.loads(players_request.headers["X-Fantasy-Filter"])["players"]
    assert sent["filterStatus"] == {"value": ["FREEAGENT"]}
    assert "filterIds" not in sent


@pytest.mark.usefixtures("configured")
def test_a_pool_read_is_bounded_by_the_limit_it_was_given() -> None:
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    read_players_tool(record, {"limit": 7})

    (players_request,) = [
        request for request in asked if request.url.params["view"] != "mSettings"
    ]
    sent = json.loads(players_request.headers["X-Fantasy-Filter"])["players"]
    assert sent["limit"] == 7


@pytest.mark.usefixtures("configured")
def test_the_market_ordering_the_board_prices_against_reaches_the_agent() -> None:
    # A board reads an absent rank as a player the draft will leave, so a rank
    # ESPN published and this dropped would price every position against nobody.
    _, record = recorded(league_or_players(WEEK_PROJECTION))

    read = read_players_tool(record)

    (player,) = read["players"]
    assert player["draft_ranks"] == {"STANDARD": 3, "PPR": 1}


@pytest.mark.usefixtures("configured")
def test_naming_one_surface_leaves_the_others_behind() -> None:
    # Six surfaces arrive per player and a season board reads one of them.
    _, record = recorded(league_or_players(WEEK_PROJECTION, SEASON_PROJECTION))

    both = read_players_tool(record)
    (player,) = both["players"]
    assert len(player["stats"]) == 2

    _, record = recorded(league_or_players(WEEK_PROJECTION, SEASON_PROJECTION))
    season = read_players_tool(record, {"surfaces": ["projection:season"]})

    (player,) = season["players"]
    (line,) = player["stats"]
    assert line["surface"]["horizon"] == "season"
    assert line["surface"]["kind"] == "projection"


@pytest.mark.usefixtures("configured")
def test_a_surface_nobody_publishes_is_refused_rather_than_matched() -> None:
    # Keeping nothing reads exactly like a player ESPN publishes no figure for,
    # and a name the caller invented would arrive as that silently.
    _, record = recorded(league_or_players(WEEK_PROJECTION, SEASON_PROJECTION))

    with pytest.raises(ToolError) as refusal:
        anyio.run(
            server(record).call_tool,
            "espn_get_players",
            {"surfaces": ["ranking:season"]},
        )

    assert "ranking:season" in str(refusal.value)
    assert "projection:season" in str(refusal.value)


class Clock:
    """The cache's clock, which the test moves rather than waits on."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.usefixtures("configured")
def test_a_figure_served_from_the_cache_says_how_old_it_is(tmp_path: Path) -> None:
    # A projection moves, and one taken from the shared file reads exactly like
    # one ESPN stands behind now unless the read says otherwise.
    clock = Clock()
    cache = SqliteReadCache(
        connect(tmp_path / "state.sqlite3"), source=CACHE_SOURCE, now=clock
    )
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    try:
        fresh = read_players_tool(record, cache=cache)
        clock.now = 30.0
        later = read_players_tool(record, cache=cache)
    finally:
        cache.close()

    assert fresh["age_seconds"] == 0.0
    assert later["age_seconds"] == 30.0
    # The second turn is a separate child sharing the file: the pair the first
    # one asked for is all ESPN was asked at all.
    assert len(asked) == 2
