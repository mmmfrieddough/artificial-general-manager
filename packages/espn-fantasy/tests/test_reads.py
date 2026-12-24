"""What the reads put on the wire, and what they do with the answer."""

import json
from typing import Any

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import (
    SeasonSimulation,
    SeasonState,
    SimulationOdds,
    SimulationRun,
    TemplatePlayer,
    read_league_schedule,
    read_season_simulation,
    read_season_state,
    read_template_projections,
    read_template_season,
    simulation_odds,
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


def result(season: int, week: int, stats: dict[str, float]) -> dict[str, Any]:
    return {
        "id": f"01{season}{week}",
        "seasonId": season,
        "scoringPeriodId": week,
        "statSourceId": 0,
        "statSplitTypeId": 1,
        "stats": stats,
    }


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
                    "droppable": False,
                    "ownership": ownership,
                    "stats": [
                        {"id": "11202617", "appliedTotal": 9.5, "stats": {"53": 4.0}},
                        {"id": "102026", "appliedTotal": 150.0, "stats": {"53": 70}},
                        {"id": "122026", "appliedTotal": 0.0, "stats": {}},
                        result(2026, 16, {"53": 7}),
                        result(2026, 15, {}),
                        result(2025, 18, {"53": 3}),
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
        read = await read_template_projections(http, season=2026, scoring_period=17)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/seasons/2026/segments/0/leaguedefaults/3")
    assert request.url.params["scoringPeriodId"] == "17"
    named = json.loads(request.headers["x-fantasy-filter"])["players"][
        "filterStatsForTopScoringPeriodIds"
    ]
    assert named == {
        "value": 17,
        "additionalValue": ["11202616", "11202617", "11202618", "102026", "122026"],
    }
    assert read.weeks == {
        16: {1: None, 2: None},
        17: {1: {"53": 4.0}, 2: None},
        18: {1: None, 2: None},
    }
    # A week he sat out is kept as one, and last season's game is not.
    assert read.results == {(1, 16): {"53": 7}, (1, 15): {}}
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
            droppable=False,
            ownership=ownership,
        ),
        2: TemplatePlayer(
            name=None,
            pro_team_id=None,
            position_id=None,
            eligible_slots=(),
            injury_status=None,
            last_news_at=None,
            droppable=None,
            ownership=None,
        ),
    }


async def test_the_template_season_files_each_line_by_source_and_split() -> None:
    seen: list[httpx.Request] = []

    def stored(
        source: int, split: int, week: int, season: int = 2026
    ) -> dict[str, object]:
        return {
            "seasonId": season,
            "statSourceId": source,
            "statSplitTypeId": split,
            "scoringPeriodId": week,
            "proTeamId": 14,
            "externalId": f"40177{week:04}",
            "stats": {"53": float(week)},
        }

    payload = {
        "players": [
            {
                "player": {
                    "id": 1,
                    "fullName": "Puka Nacua",
                    "proTeamId": 14,
                    "defaultPositionId": 3,
                    "stats": [
                        stored(0, 1, 12),
                        stored(1, 1, 12),
                        stored(1, 1, 13),
                        stored(0, 0, 0),
                        stored(1, 2, 0),
                        stored(0, 1, 12, season=2025),
                        {**stored(0, 1, 11), "stats": {}},
                    ],
                }
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=payload)

    http = build_client(handler, clock=FakeClock(), credentials=None)
    try:
        read = await read_template_season(http, season=2026, max_age=0.0)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/seasons/2026/segments/0/leaguedefaults/3")
    # The week's result alone: projections, another season's lines and an
    # empty line are left out.
    assert {
        key: (line.pro_team_id, dict(line.components))
        for key, line in read.results.items()
    } == {(1, 12): (14, {53: 12.0})}
    assert {player: dict(line.components) for player, line in read.totals.items()} == {
        1: {53: 0.0}
    }
    assert read.players[1].position_id == 3


async def test_the_season_state_comes_back_as_espn_sent_it() -> None:
    answer = {"currentSeason": {"id": 2026, "currentScoringPeriod": {"id": 14}}}
    http = build_client(
        lambda request: httpx.Response(200, json=answer), clock=FakeClock()
    )
    try:
        state = await read_season_state(http)
    finally:
        await http.aclose()

    assert state == SeasonState(season=2026, scoring_period=14)


async def test_the_season_simulation_comes_back_run_by_run_as_espn_sent_it() -> None:
    seen: list[httpx.Request] = []
    # Trimmed from a test league's `allon`.
    leader = {"id": 1, "championPct": 0.3205, "playoffByePct": 0.0, "playoffPct": 1.0}
    trailer = {"id": 2, "championPct": 0.0, "playoffByePct": 0.0, "playoffPct": 0.0}
    answers = [
        {
            "scheduleSimulations": {
                "currentResults": {
                    "creationInfo": {"date": 1796546437040},
                    "simulationCount": 4000.0,
                    "teams": [leader, trailer],
                },
                "draftDayResults": {
                    "creationInfo": {"date": 1792303398650},
                    "simulationCount": 4000.0,
                    "teams": [leader],
                },
            }
        },
        # A league ESPN has not simulated yet.
        {"teams": []},
        # A team whose odds cannot be read.
        {
            "scheduleSimulations": {
                "currentResults": {
                    "creationInfo": {"date": 1796546437040},
                    "teams": [{"id": 1, "championPct": 0.3205}],
                }
            }
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answers.pop(0))

    http = build_client(handler, clock=FakeClock())
    try:
        simulated = await read_season_simulation(http, season=2026, league_id=9998887)
        unsimulated = await read_season_simulation(http, season=2026, league_id=9998887)
        with pytest.raises(EspnUnavailableError):
            await read_season_simulation(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()

    assert seen[0].url.params.get_list("view") == ["allon"]
    assert json.loads(seen[0].headers["X-Fantasy-Filter"]) == {
        "players": {"filterIds": {"value": [0]}},
        "schedule": {"filterMatchupPeriodIds": {"value": [0]}},
    }
    assert "/seasons/2026/segments/0/leagues/9998887" in seen[0].url.path
    assert simulated == SeasonSimulation(
        current=SimulationRun(run_at=1796546437.04, teams={1: leader, 2: trailer}),
        draft_day=SimulationRun(run_at=1792303398.65, teams={1: leader}),
    )
    assert unsimulated == SeasonSimulation(current=None, draft_day=None)
    assert simulation_odds(leader) == SimulationOdds(
        title_chance=0.3205, bye_chance=0.0, playoff_chance=1.0
    )
