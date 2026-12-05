"""What the reads put on the wire, and what they do with the answer."""

import json

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import (
    SeasonState,
    TemplatePlayer,
    read_league_schedule,
    read_positional_ratings,
    read_season_state,
    read_template_projections,
)
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio

EMPTY_LEAGUE_SCHEDULE = {
    "status": {"currentMatchupPeriod": 1},
    "settings": {
        "scheduleSettings": {
            "matchupPeriodCount": 14,
            "matchupPeriods": {},
            "divisions": [{"id": 0, "name": "League Standings"}],
        }
    },
    "schedule": [],
}


async def test_composed_views_reach_espn_as_repeated_keys() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=EMPTY_LEAGUE_SCHEDULE)

    http = build_client(handler, clock=FakeClock())
    try:
        await read_league_schedule(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()

    (request,) = seen
    # One view would silently win if these collapsed into a single-valued key.
    assert request.url.params.get_list("view") == ["mMatchupScore", "mSettings"]
    assert "/seasons/2026/segments/0/leagues/9998887" in request.url.path


async def test_a_body_the_parser_cannot_use_is_reported_as_an_espn_failure() -> None:
    http = build_client(
        lambda request: httpx.Response(200, json={"schedule": []}), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_league_schedule(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()


async def test_the_template_read_names_every_week_and_both_season_records() -> None:
    seen: list[httpx.Request] = []
    ownership = {"percentOwned": 99.6, "percentStarted": 97.1, "percentChange": 0.02}
    payload = {
        "players": [
            {
                "player": {
                    "id": 1,
                    "fullName": "Puka Nacua",
                    "proTeamId": 14,
                    "defaultPositionId": 3,
                    "eligibleSlots": [3, 4, 5, 23, 7, 20, 21],
                    "injuryStatus": "QUESTIONABLE",
                    "lastNewsDate": 1796477428294,
                    "ownership": ownership,
                    "stats": [
                        {"id": "11202617", "appliedTotal": 9.5, "stats": {"53": 4.0}},
                        {"id": "102026", "appliedTotal": 150.0, "stats": {"53": 70}},
                        {"id": "122026", "appliedTotal": 0.0, "stats": {}},
                    ],
                }
            },
            {"player": {"id": 2, "stats": None}},
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=payload)

    http = build_client(handler, clock=FakeClock(), credentials=None)
    try:
        read = await read_template_projections(http, season=2026, first_week=17)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/seasons/2026/segments/0/leaguedefaults/3")
    assert request.url.params["scoringPeriodId"] == "17"
    named = json.loads(request.headers["x-fantasy-filter"])["players"][
        "filterStatsForTopScoringPeriodIds"
    ]
    assert named == {
        "value": 1,
        "additionalValue": ["11202617", "11202618", "102026", "122026"],
    }
    assert read.weeks == {17: {1: {"53": 4.0}, 2: None}, 18: {1: None, 2: None}}
    # The stat components arrive as ESPN sent them, an integer staying one, so
    # a record kept from them spells them as ESPN did.
    assert json.dumps(read.season[1]) == '{"53": 70}'
    assert read.rest_of_season == {1: None, 2: None}
    assert read.players == {
        1: TemplatePlayer(
            name="Puka Nacua",
            pro_team_id=14,
            position_id=3,
            eligible_slots=(3, 4, 5, 23, 7, 20, 21),
            injury_status="QUESTIONABLE",
            last_news_at=1796477428.294,
            ownership=ownership,
        ),
        2: TemplatePlayer(
            name=None,
            pro_team_id=None,
            position_id=None,
            eligible_slots=(),
            injury_status=None,
            last_news_at=None,
            ownership=None,
        ),
    }


async def test_the_season_state_and_the_ratings_come_back_as_espn_sent_them() -> None:
    answers = {
        "/apis/v3/games/ffl": {
            "currentSeason": {"id": 2026, "currentScoringPeriod": {"id": 14}}
        },
        "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/9998887": {
            "positionAgainstOpponent": {"positionalRatings": {"1": {"average": 3.2}}}
        },
    }
    http = build_client(
        lambda request: httpx.Response(200, json=answers[request.url.path]),
        clock=FakeClock(),
    )
    try:
        state = await read_season_state(http)
        ratings = await read_positional_ratings(
            http, season=2026, league_id=9998887, scoring_period=15
        )
    finally:
        await http.aclose()

    assert state == SeasonState(season=2026, scoring_period=14)
    assert ratings == {"positionalRatings": {"1": {"average": 3.2}}}


async def test_ratings_missing_from_the_answer_are_an_espn_failure() -> None:
    http = build_client(lambda request: httpx.Response(200, json={}), clock=FakeClock())
    try:
        with pytest.raises(EspnUnavailableError):
            await read_positional_ratings(
                http, season=2026, league_id=9998887, scoring_period=15
            )
    finally:
        await http.aclose()
