"""How a refused check is read, which decides whether the owner is asked to go
and fetch cookies again."""

from collections.abc import Callable

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import (
    ConnectionHealth,
    check_connection,
    check_credentials,
    read_fan_leagues,
)
from espn_fantasy.transport import EspnUnreadableError, TransportPolicy

pytestmark = pytest.mark.anyio

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4


def denied(status: int) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(status, json={"messages": ["denied"]})


@pytest.mark.parametrize(
    ("status", "expected_team_id", "health"),
    [
        # The pair explains this one and so does a league the account was never
        # in, and only the second reading is available before one has worked.
        (401, None, "suspected_invalid"),
        (401, TEAM_ID, "invalid"),
        (403, TEAM_ID, "suspected_invalid"),
        (404, TEAM_ID, "unknown"),
        (400, None, "unknown"),
        (500, TEAM_ID, "upstream_unavailable"),
    ],
)
async def test_a_refusal_is_read_by_what_it_narrows_to(
    status: int, expected_team_id: int | None, health: ConnectionHealth
) -> None:
    http = build_client(
        denied(status), clock=FakeClock(), policy=TransportPolicy(max_attempts=1)
    )

    check = await check_connection(
        http,
        season=SEASON,
        league_id=LEAGUE_ID,
        swid=SWID,
        expected_team_id=expected_team_id,
    )

    assert check.health == health
    assert check.identity is None


async def test_a_check_the_adapter_never_sent_learns_nothing() -> None:
    # A cooled-down client answers without asking ESPN, and reporting that as
    # an upstream failure would put a working pair under suspicion.
    http = build_client(
        denied(403),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1, cooldown_after_failures=1),
    )

    async def health() -> ConnectionHealth:
        check = await check_connection(
            http,
            season=SEASON,
            league_id=LEAGUE_ID,
            swid=SWID,
            expected_team_id=TEAM_ID,
        )
        return check.health

    assert await health() == "suspected_invalid"
    assert await health() == "unknown"


@pytest.mark.parametrize(
    ("status", "health"),
    [
        (204, "valid"),
        (401, "invalid"),
        (403, "suspected_invalid"),
        (500, "upstream_unavailable"),
    ],
)
async def test_a_pair_is_judged_by_the_heartbeat_alone(
    status: int, health: ConnectionHealth
) -> None:
    # No league is named, so a refusal has nothing else it could be about, and
    # the first-contact reading a league read needs does not arise.
    http = build_client(
        lambda request: httpx.Response(status),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1),
    )

    assert (await check_credentials(http)).health == health


async def test_the_league_list_carries_what_the_owner_picks_by() -> None:
    # A bare id is not something an owner can choose between, and ESPN reports
    # no team name here, so the league name is the whole of what identifies one.
    entry = {
        "typeId": 9,
        "metaData": {
            "entry": {
                "entryId": 4,
                "gameId": 1,
                "seasonId": SEASON,
                "name": "Fantasy Football 2026",
                "groups": [
                    {
                        "groupId": LEAGUE_ID,
                        "groupName": "Synthetic",
                        "groupManager": True,
                    }
                ],
            }
        },
    }
    http = build_client(
        lambda request: httpx.Response(
            200, json={"preferences": [entry, {"typeId": 1}]}
        ),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1),
    )

    leagues = await read_fan_leagues(http, swid=SWID)

    assert [(l.league_id, l.league_name, l.season, l.team_id) for l in leagues] == [
        (LEAGUE_ID, "Synthetic", SEASON, 4)
    ]


async def test_an_answer_that_cannot_be_read_is_not_blamed_on_espn() -> None:
    # A body ESPN served happily and this could not parse: reporting it as an
    # outage sends the owner after new cookies or a status page for a defect
    # neither can touch, and the 200 is positive evidence the pair works.
    http = build_client(
        lambda request: httpx.Response(200, json={"teams": [{"id": 4}]}),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1),
    )

    check = await check_connection(
        http, season=SEASON, league_id=LEAGUE_ID, swid=SWID, expected_team_id=TEAM_ID
    )

    assert check.health == "unknown"
    assert "does not understand" in check.detail


def preference(game_id: int, league_id: int) -> dict[str, object]:
    return {
        "typeId": 9,
        "metaData": {
            "entry": {
                "entryId": 4,
                "gameId": game_id,
                "seasonId": SEASON,
                "groups": [{"groupId": league_id, "groupName": "n"}],
            }
        },
    }


async def test_a_league_from_another_fantasy_sport_is_not_listed() -> None:
    # Every league read is addressed to `ffl`, so an entry for another sport is
    # one the owner could pick and nothing could then open.
    http = build_client(
        lambda request: httpx.Response(
            200, json={"preferences": [preference(1, LEAGUE_ID), preference(4, 777)]}
        ),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1),
    )

    leagues = await read_fan_leagues(http, swid=SWID)

    assert [league.league_id for league in leagues] == [LEAGUE_ID]


async def test_a_league_list_that_cannot_be_read_is_a_transport_error() -> None:
    # The connection check reads a transport error as evidence about the pair,
    # so a bare KeyError here would reach the agent as a Python exception.
    http = build_client(
        lambda request: httpx.Response(
            200,
            json={
                "preferences": [
                    {
                        "typeId": 9,
                        "metaData": {
                            "entry": {"gameId": 1, "groups": [{"groupName": "n"}]}
                        },
                    }
                ]
            },
        ),
        clock=FakeClock(),
        policy=TransportPolicy(max_attempts=1),
    )

    with pytest.raises(EspnUnreadableError):
        await read_fan_leagues(http, swid=SWID)
