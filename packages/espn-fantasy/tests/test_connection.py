"""How a refused check is read, which decides whether the owner is asked to go
and fetch cookies again."""

from collections.abc import Callable

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import ConnectionHealth, check_connection
from espn_fantasy.transport import TransportPolicy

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
