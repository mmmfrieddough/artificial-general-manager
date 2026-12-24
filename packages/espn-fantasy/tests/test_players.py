"""Player-read failures that would pass for a fact about the player."""

import json

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import (
    Player,
    StatHorizon,
    StatKind,
    read_players,
    read_template_players,
)

pytestmark = pytest.mark.anyio

WEEK_ONE_PROJECTION = {
    "id": "1120261",
    "statSourceId": 1,
    "statSplitTypeId": 1,
    "externalId": "20261",
    "proTeamId": 0,
    "scoringPeriodId": 1,
    "seasonId": 2026,
    "appliedTotal": 21.56760796,
    "appliedAverage": None,
    "stats": {"24": 14.2, "42": 31.0},
}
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
LAST_SEASON_WEEK_ONE = {
    "id": "01401772800",
    "statSourceId": 0,
    "statSplitTypeId": 1,
    "externalId": "401772800",
    "proTeamId": 3,
    "scoringPeriodId": 1,
    "seasonId": 2025,
    "appliedTotal": 18.4,
    "appliedAverage": None,
    "stats": {"24": 9.0},
}
UNPLAYED_SEASON = {
    "id": "002026",
    "statSourceId": 0,
    "statSplitTypeId": 0,
    "externalId": "2026",
    "scoringPeriodId": 0,
    "seasonId": 2026,
    "appliedTotal": 0.0,
    "appliedAverage": 0.0,
    "stats": {},
}
SEASON_PROJECTION = {
    "id": "102026",
    "statSourceId": 1,
    "statSplitTypeId": 0,
    "externalId": "2026",
    "scoringPeriodId": 0,
    "seasonId": 2026,
    "appliedTotal": 364.86991992,
    "appliedAverage": 21.46,
    "stats": {"24": 1150.0},
}


def player_body(
    *stats: dict[str, object], ownership: dict[str, object] | None = None
) -> dict[str, object]:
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
                    "droppable": True,
                    "draftRanksByRankType": {
                        "STANDARD": {"rank": 3, "rankType": "STANDARD"},
                        "PPR": {"rank": 1, "rankType": "PPR"},
                        "SUPERFLEX": {"rank": None, "rankType": "SUPERFLEX"},
                    },
                    **({} if ownership is None else {"ownership": ownership}),
                    "stats": list(stats),
                },
            }
        ]
    }


async def read_one(
    body: dict[str, object],
) -> tuple[list[httpx.Request], tuple[Player, ...]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    http = build_client(handler, clock=FakeClock())
    try:
        read = await read_players(
            http, season=2026, league_id=9998887, scoring_period=1
        )
    finally:
        await http.aclose()
    return seen, read.players


async def test_a_week_with_no_data_is_unknown_and_a_scoreless_game_is_zero() -> None:
    _, players = await read_one(
        player_body(UNPLAYED_WEEK, SCORELESS_GAME, UNPLAYED_SEASON)
    )

    (player,) = players
    unplayed = player.weekly_result(season=2025, scoring_period=7)
    scoreless = player.weekly_result(season=2025, scoring_period=13)
    assert unplayed is not None and scoreless is not None
    # Both arrive as `appliedTotal: 0.0`, and only the component map separates
    # them.
    assert unplayed.points is None
    assert unplayed.component_count == 0
    assert scoreless.points == 0.0
    assert scoreless.component_count == 3

    to_date = player.season_result(season=2026)
    assert to_date is not None
    assert to_date.points is None
    assert to_date.average is None


async def test_surfaces_are_identified_rather_than_conflated() -> None:
    _, players = await read_one(
        player_body(
            WEEK_ONE_PROJECTION, LAST_SEASON_WEEK_ONE, SEASON_PROJECTION, SCORELESS_GAME
        )
    )

    (player,) = players
    projection = player.pregame_projection(season=2026, scoring_period=1)
    assert projection is not None
    assert projection.points == pytest.approx(21.56760796)

    # The window reaches back across the season boundary, so week 1 alone names
    # two different games.
    assert player.pregame_projection(season=2025, scoring_period=1) is None
    last_season = player.weekly_result(season=2025, scoring_period=1)
    assert last_season is not None
    assert last_season.points == pytest.approx(18.4)
    assert player.recent_results(season=2026, scoring_period=1) == ()
    assert (last_season.game_id, last_season.pro_team_id) == (401772800, 3)

    season = player.season_projection(season=2026)
    assert season is not None
    assert season.surface.horizon is StatHorizon.SEASON
    assert season.surface.kind is StatKind.PROJECTION
    assert season.points == pytest.approx(364.86991992)
    assert (projection.game_id, projection.pro_team_id) == (None, None)


async def test_the_request_names_every_surface_the_recent_window_would_drop() -> None:
    seen, _ = await read_one(player_body(WEEK_ONE_PROJECTION))

    (request,) = seen
    sent = json.loads(request.headers["x-fantasy-filter"])["players"]
    # Asking for recent results replaces the stat set, so a surface absent from
    # `additionalValue` comes back missing.
    window = sent["filterStatsForTopScoringPeriodIds"]
    assert window["additionalValue"] == ["1120261", "102026", "002026"]
    assert window["value"] > 0
    assert request.url.params["scoringPeriodId"] == "1"
    # The unbounded read costs megabytes, so the default is never it.
    assert sent["limit"] > 0
    assert "sortPercOwned" in sent
    # Each player's `rankings`, most of his record, are read by nothing.
    assert sent["filterRanksForScoringPeriodIds"] == {"value": [99]}


async def test_a_weeks_results_are_asked_for_by_naming_its_games() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=player_body(LAST_SEASON_WEEK_ONE))

    http = build_client(handler, clock=FakeClock())
    try:
        await read_players(
            http,
            season=2026,
            league_id=9998887,
            scoring_period=1,
            results_of=[401772800, 401772801],
        )
    finally:
        await http.aclose()

    (request,) = seen
    sent = json.loads(request.headers["x-fantasy-filter"])["players"]
    named = sent["filterStatsForTopScoringPeriodIds"]["additionalValue"]
    assert named[-2:] == ["01401772800", "01401772801"]


async def test_the_template_answers_for_named_players_in_any_season() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=player_body(LAST_SEASON_WEEK_ONE))

    http = build_client(handler, clock=FakeClock(), credentials=None)
    try:
        read = await read_template_players(
            http,
            season=2025,
            scoring_period=1,
            also_projected=range(2, 19),
            recent_results=18,
            player_ids=[4429795],
        )
    finally:
        await http.aclose()

    (request,) = seen
    assert "/seasons/2025/segments/0/leaguedefaults/3" in str(request.url)
    sent = json.loads(request.headers["x-fantasy-filter"])["players"]
    assert sent["filterIds"] == {"value": [4429795]}
    named = sent["filterStatsForTopScoringPeriodIds"]["additionalValue"]
    assert named[:18] == [f"112025{week}" for week in range(1, 19)]
    (player,) = read.players
    result = player.weekly_result(season=2025, scoring_period=1)
    assert result is not None and result.pro_team_id == 3


async def test_the_market_ordering_a_board_prices_against_is_kept() -> None:
    # A board reads an absent rank as a player the draft is expected to leave,
    # so a rank ESPN published and this dropped prices a whole position
    # against nobody, and the board that comes out looks ordinary.
    _, players = await read_one(player_body(SEASON_PROJECTION))

    (player,) = players
    # A rank ESPN carries as null is absent rather than zero, which would sort
    # ahead of every real one.
    assert player.draft_ranks == {"STANDARD": 3, "PPR": 1}


async def test_the_share_of_leagues_rostering_him_is_read_and_an_absent_one_is_unknown() -> (
    None
):
    # An absent share read as zero would sort a player ESPN said nothing about
    # beneath every one nobody rosters.
    _, owned = await read_one(
        player_body(ownership={"percentOwned": 99.94, "percentStarted": 97.1})
    )
    _, unreported = await read_one(player_body())

    assert [player.percent_owned for player in owned + unreported] == [99.94, None]
