"""Player figures the agent would act on as facts they are not: a week nobody
played reported as a scoreless one, one figure read for another, a pool filter
that silently matched everyone, and a cached projection read as the one ESPN
holds now.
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
from fantasy_state import SqliteReadCache, connect, read_credentials
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    CHICAGO,
    DETROIT,
    GAME_WEEK,
    MEMBERS,
    NFL_BODY,
    SEASON,
    SWID,
    install,
    league_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

CURRENT_WEEK = GAME_WEEK
HOLDING_TEAM = 1
RUNNING_BACK_SLOT = 2

LEAGUE_BODY = league_body(
    scoring_period=CURRENT_WEEK,
    current_matchup=CURRENT_WEEK,
    first_period=1,
    final_period=17,
    lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
)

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
SEASON_RESULT = {
    "id": "0020265",
    "statSourceId": 0,
    "statSplitTypeId": 0,
    "seasonId": SEASON,
    "appliedTotal": 88.4,
    "appliedAverage": 17.68,
    "stats": {"24": 60.0},
}

TEAMS_BODY: dict[str, Any] = {
    "teams": [
        {
            "id": HOLDING_TEAM,
            "abbrev": "HLD",
            "name": "The Holding Team",
            "owners": [SWID],
            "playoffSeed": 1,
            "waiverRank": 1,
            "transactionCounter": {"acquisitionBudgetSpent": 0},
            "record": {
                "overall": {
                    "wins": 1,
                    "losses": 1,
                    "ties": 0,
                    "pointsFor": 1.0,
                    "pointsAgainst": 1.0,
                }
            },
        }
    ],
    "members": MEMBERS,
}


WAIVER_RUN_MS = 1790751600000
"""Wednesday September 30, 2026 at 03:00 Eastern, as ESPN sends it."""


def players_body(
    *stats: dict[str, Any],
    status: str = "ONTEAM",
    count: int = 1,
    pro_team_id: int = DETROIT,
) -> dict[str, Any]:
    return {
        "players": [
            {
                "id": 4429795 + which,
                "status": status,
                "onTeamId": HOLDING_TEAM if status == "ONTEAM" else 0,
                "lineupLocked": False,
                "rosterLocked": False,
                "tradeLocked": True,
                **({"waiverProcessDate": WAIVER_RUN_MS} if status == "WAIVERS" else {}),
                "player": {
                    "id": 4429795 + which,
                    "fullName": "Jahmyr Gibbs",
                    "defaultPositionId": RUNNING_BACK_SLOT,
                    "eligibleSlots": [2, 3, 23, 7, 20, 21],
                    "proTeamId": pro_team_id,
                    "injuryStatus": "ACTIVE",
                    "injured": False,
                    "draftRanksByRankType": {
                        "STANDARD": {"rank": 3, "rankType": "STANDARD"},
                        "PPR": {"rank": 1, "rankType": "PPR"},
                    },
                    "stats": list(stats),
                },
            }
            for which in range(count)
        ]
    }


def recorded(handler: MockHandler) -> tuple[list[httpx.Request], MockHandler]:
    """The same handler, with every request it answered kept."""
    asked: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return handler(request)

    return asked, record


def answering(pool: Callable[[httpx.Request], dict[str, Any]]) -> MockHandler:
    """Answer whichever of the four reads a player tool makes."""

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params["view"]
        if view == "mSettings":
            return httpx.Response(200, json=LEAGUE_BODY)
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        return httpx.Response(200, json=pool(request))

    return handler


def league_or_players(*stats: dict[str, Any], status: str = "ONTEAM") -> MockHandler:
    return answering(lambda _: players_body(*stats, status=status))


def pool_of(size: int, *stats: dict[str, Any]) -> MockHandler:
    """A league whose unrostered pool holds `size` players.

    Clamped to the players the filter matched, the way ESPN clamps a bound.
    """

    def answer(request: httpx.Request) -> dict[str, Any]:
        return players_body(
            *stats, status="FREEAGENT", count=min(size, player_filter(request)["limit"])
        )

    return answering(answer)


def player_filter(request: httpx.Request) -> dict[str, Any]:
    """The player selection a request carried."""
    sent: dict[str, Any] = json.loads(request.headers["X-Fantasy-Filter"])["players"]
    return sent


def pool_request(asked: list[httpx.Request]) -> dict[str, Any]:
    """The one request that asked for players, and the filter it carried."""
    (request,) = [one for one in asked if one.url.params["view"] == "kona_player_info"]
    return player_filter(request)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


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


def call(
    handler: MockHandler,
    tool: str = "espn_get_players",
    arguments: Any = None,
    cache: SqliteReadCache | None = None,
) -> Any:
    if arguments is None:
        arguments = {"player_ids": [4429795]} if tool == "espn_get_players" else {}
    result = anyio.run(server(handler, cache).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_a_week_nobody_played_reaches_the_agent_as_unknown_rather_than_zero() -> None:
    # ESPN sends a total of zero for both, and only the component count
    # separates them, so a zero that flattened here would be acted on as a
    # scoreless game the player was fit for.
    read = call(league_or_players(UNPLAYED_WEEK, SCORELESS_GAME))

    (player,) = read["players"]
    scoreless, unplayed = player["recent"]
    assert (scoreless["scoring_period"], scoreless["points"]) == (13, 0.0)
    assert (unplayed["scoring_period"], unplayed["points"]) == (7, None)


@pytest.mark.usefixtures("configured")
def test_the_season_and_week_figures_stay_apart_rather_than_answering_for_each_other() -> (
    None
):
    # ESPN separates them by two numeric fields nobody reading the row can see,
    # and a season total read as a week is what a lineup is set on.
    read = call(league_or_players(WEEK_PROJECTION, SEASON_PROJECTION, SEASON_RESULT))

    (player,) = read["players"]
    assert read["scoring_period"] == CURRENT_WEEK
    assert player["projected_points"] == 21.56760796
    assert player["season_projected_points"] == 365.66727684
    assert player["season_points"] == 88.4
    assert player["recent"] == []


def weekly_result(scoring_period: int, points: float) -> dict[str, Any]:
    return {
        "id": f"0140187294{scoring_period}",
        "statSourceId": 0,
        "statSplitTypeId": 1,
        "externalId": f"40187294{scoring_period}",
        "scoringPeriodId": scoring_period,
        "seasonId": SEASON,
        "appliedTotal": points,
        "appliedAverage": None,
        "stats": {"24": points},
    }


@pytest.mark.usefixtures("configured")
def test_the_period_in_play_is_scored_once_whichever_period_is_projected() -> None:
    # Keyed off the period asked for, a look ahead would report next week's
    # points as none scored, and a week still being played would appear
    # among the recent results as though it were closed.
    read = call(
        league_or_players(
            weekly_result(CURRENT_WEEK, 35.3), weekly_result(CURRENT_WEEK - 1, 11.1)
        ),
        arguments={"player_ids": [4429795], "scoring_period": CURRENT_WEEK + 1},
    )

    (player,) = read["players"]
    assert player["current_period_points"] == 35.3
    assert [game["scoring_period"] for game in player["recent"]] == [CURRENT_WEEK - 1]


@pytest.mark.usefixtures("configured")
def test_a_player_is_named_rather_than_numbered_and_says_who_holds_him() -> None:
    read = call(league_or_players(WEEK_PROJECTION))

    (player,) = read["players"]
    assert (player["position"], player["pro_team"]) == ("RB", "DET")
    assert (player["status"], player["fantasy_team"]) == (
        "rostered",
        TEAMS_BODY["teams"][0]["name"],
    )
    # Slots 3, 7, 20 and 21 are ones this league does not start.
    assert player["eligible"] == ["RB", "FLEX"]
    assert player["locks"] == ["trade"]
    # Detroit's bye rather than the first one the season document lists.
    assert player["bye_week"] == 8


@pytest.mark.usefixtures("configured")
def test_the_home_side_of_a_game_reports_the_other_club_as_its_opponent() -> None:
    # The same game reaches the away side through the roster tools, and a
    # reader keyed off a fixed side names one of the two clubs as its own
    # opponent without anything looking wrong.
    read = call(league_or_players(WEEK_PROJECTION))

    (player,) = read["players"]
    assert (player["game"]["kind"], player["game"]["opponent"]) == ("scheduled", "KC")
    assert player["game"]["is_home"] is True


@pytest.mark.usefixtures("configured")
def test_a_bye_is_told_apart_from_a_week_espn_published_no_game_for() -> None:
    # Both leave the player with no game and no projection worth acting on,
    # and only one of them is a fact about the player rather than about ESPN.
    handler = answering(lambda _: players_body(WEEK_PROJECTION, pro_team_id=CHICAGO))

    read = call(handler)

    (player,) = read["players"]
    assert player["game"] == {
        "kind": "bye",
        "opponent": None,
        "is_home": None,
        "kickoff": None,
    }
    assert player["bye_week"] == CURRENT_WEEK


@pytest.mark.usefixtures("configured")
def test_the_week_projected_is_the_one_the_league_is_on() -> None:
    # Nothing else tells the agent which week it is, and a projection for
    # another one answers the question it asked without saying so.
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    read = call(record)

    assert read["scoring_period"] == CURRENT_WEEK
    (request,) = [one for one in asked if one.url.params["view"] == "kona_player_info"]
    assert request.url.params["scoringPeriodId"] == str(CURRENT_WEEK)


@pytest.mark.usefixtures("configured")
def test_available_players_asks_for_both_pools_nobody_holds() -> None:
    # A free agent is added outright and a player on waivers is claimed, so a
    # read that took only one of the two hides half of what can be had.
    asked, record = recorded(league_or_players(WEEK_PROJECTION, status="WAIVERS"))

    read = call(record, "espn_get_available_players", {"limit": 3})

    sent = pool_request(asked)
    assert sent["filterStatus"] == {"value": ["FREEAGENT", "WAIVERS"]}
    assert "filterIds" not in sent
    (player,) = read["players"]
    assert (player["status"], player["fantasy_team"]) == ("waivers", None)
    # The run a claim processes at is what every waiver check is timed from.
    assert player["waiver_clears_at"] == "2026-09-30T07:00:00Z"


@pytest.mark.usefixtures("configured")
def test_a_pool_the_bound_cut_says_so_rather_than_passing_for_the_whole_pool() -> None:
    # A bound reached and a pool exhausted return the same number of players,
    # and a caller that cannot separate them prices replacement against the
    # first page as though it were the whole market.
    asked, record = recorded(pool_of(9, WEEK_PROJECTION))

    read = call(record, "espn_get_available_players", {"limit": 3})

    assert read["more_available"] is True
    # One past the bound is what asks the question.
    assert pool_request(asked)["limit"] == 4
    # ESPN orders the body by the sort the bound required, so the one dropped
    # is the last: taking any other end of the page silently reorders the pool.
    assert [player["player_id"] for player in read["players"]] == [
        4429795,
        4429796,
        4429797,
    ]


@pytest.mark.usefixtures("configured")
def test_a_pool_ending_where_the_reply_does_is_not_reported_as_cut() -> None:
    # The false answer costs the other way round: an agent told there is more
    # behind a pool it has already read whole raises the bound against a wall.
    _, record = recorded(pool_of(3, WEEK_PROJECTION))

    read = call(record, "espn_get_available_players", {"limit": 3})

    assert read["more_available"] is False
    assert len(read["players"]) == 3


@pytest.mark.usefixtures("configured")
def test_a_read_naming_its_players_carries_no_bound_to_report() -> None:
    # ESPN takes an exact id set or a bound and never both, so this read has
    # none to reach. A flag here could only ever say false, which reads as an
    # assurance that nothing is missing.
    asked, record = recorded(league_or_players(WEEK_PROJECTION))

    read = call(record, "espn_get_players", {"player_ids": [4429795]})

    assert "limit" not in pool_request(asked)
    assert "more_available" not in read


@pytest.mark.usefixtures("configured")
def test_a_slot_narrows_the_pool_to_players_who_could_start_there() -> None:
    asked, record = recorded(league_or_players(WEEK_PROJECTION, status="FREEAGENT"))

    call(record, "espn_get_available_players", {"slots": ["RB"]})

    assert pool_request(asked)["filterSlotIds"] == {"value": [RUNNING_BACK_SLOT]}


@pytest.mark.usefixtures("configured")
def test_a_slot_this_league_does_not_start_is_refused_rather_than_ignored() -> None:
    # ESPN drops a filter key it does not recognize instead of refusing it, so
    # a slot that reached the wire unchecked would read as a pool with no
    # filter at all: every position, presented as the one that was asked for.
    _, record = recorded(league_or_players(WEEK_PROJECTION))

    with pytest.raises(ToolError) as refusal:
        anyio.run(
            server(record).call_tool,
            "espn_get_available_players",
            {"slots": ["Bench"]},
        )

    assert "Bench" in str(refusal.value)
    assert "FLEX" in str(refusal.value)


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
        fresh = call(record, cache=cache)
        clock.now = 30.0
        later = call(record, cache=cache)
    finally:
        cache.close()

    assert fresh["age_seconds"] == 0.0
    assert later["age_seconds"] == 30.0
    # The second turn is a separate child sharing the file, so every read it
    # made was answered from what the first one stored.
    assert len(asked) == 4
