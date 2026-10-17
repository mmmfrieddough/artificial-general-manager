"""What the schedule reads put on the wire, and what they do with the answer."""

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import read_league_schedule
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
