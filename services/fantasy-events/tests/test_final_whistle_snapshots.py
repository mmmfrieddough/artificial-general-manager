"""A snapshot read after ESPN has absorbed its game would make the game look
never absorbed, so one is taken only where the game's end was seen, and taken
then."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.games_feed import open_site_client
from espn_fantasy.transport import EspnHttpClient
from fantasy_events.snapshots import Snapshots
from fantasy_state import open_projection_snapshots

pytestmark = pytest.mark.anyio

SEASON = 2026
WEEK = 5
KICKOFF = datetime(2026, 10, 11, 17, 0, tzinfo=UTC)
GAME = 401872990
DETROIT, KANSAS_CITY, CHICAGO = 8, 12, 3
RECEIVER, KICKER = 3, 5


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def schedule() -> dict[str, Any]:
    game = {
        "id": GAME,
        "scoringPeriodId": WEEK,
        "homeProTeamId": DETROIT,
        "awayProTeamId": KANSAS_CITY,
        "startTimeTBD": False,
        "date": int(KICKOFF.timestamp() * 1000),
        "validForLocking": True,
    }
    return {
        "settings": {
            "proTeams": [
                {
                    "id": team,
                    "abbrev": abbrev,
                    "byeWeek": 9,
                    "proGamesByScoringPeriod": {str(WEEK): [game]},
                }
                for team, abbrev in ((DETROIT, "DET"), (KANSAS_CITY, "KC"))
            ]
        }
    }


def projection(week: int, targets: float, carries: float, points: float) -> Any:
    return {
        "id": f"11{SEASON}{week}",
        "statSourceId": 1,
        "statSplitTypeId": 1,
        "scoringPeriodId": week,
        "seasonId": SEASON,
        "appliedTotal": points,
        "stats": {"58": targets, "23": carries, "53": 1.0},
    }


def pool_player(player_id: int, team: int, position: int) -> Any:
    return {
        "id": player_id,
        "status": "FREEAGENT",
        "onTeamId": 0,
        "lineupLocked": False,
        "rosterLocked": False,
        "tradeLocked": False,
        "player": {
            "id": player_id,
            "fullName": f"Player {player_id}",
            "defaultPositionId": position,
            "eligibleSlots": [],
            "proTeamId": team,
            "injured": False,
            "stats": [
                projection(WEEK + 1, 6.0, 2.0, 11.0),
                projection(WEEK + 2, 5.0, 1.0, 10.0),
            ],
        },
    }


POOL = {
    "players": [
        pool_player(1, DETROIT, RECEIVER),
        pool_player(2, KANSAS_CITY, KICKER),
        pool_player(3, CHICAGO, RECEIVER),
    ]
}


class Feed:
    """The games feed, answering each read with the next stage given."""

    def __init__(self, *stages: str) -> None:
        self.stages = list(stages)
        self.asked: list[httpx.Request] = []

    def client(self) -> httpx.AsyncClient:
        def handle(request: httpx.Request) -> httpx.Response:
            self.asked.append(request)
            stage = self.stages.pop(0)
            return httpx.Response(
                200, json={"events": [{"id": str(GAME), "status": stage}]}
            )

        return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def espn(asked: list[httpx.Request]) -> EspnHttpClient:
    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if request.url.params.get("view") == "proTeamSchedules_wl":
            return httpx.Response(200, json=schedule())
        return httpx.Response(200, json=POOL)

    return EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="S2"),
        transport=httpx.MockTransport(handle),
        telemetry=lambda record: None,
    )


async def polled(
    tmp_path: Path, feed: Feed, *times: datetime
) -> tuple[dict[int, Any], list[httpx.Request]]:
    store = open_projection_snapshots(tmp_path / "durable.sqlite3")
    clock = iter(times)
    now = [KICKOFF]

    def tick() -> datetime:
        return now[0]

    snapshots = Snapshots(store, feed.client(), now=tick)
    asked: list[httpx.Request] = []
    http = espn(asked)
    for at in clock:
        now[0] = at
        await snapshots.poll(http, season=SEASON)
    taken = store.read(season=SEASON, game_ids=[GAME])
    await http.aclose()
    await snapshots.aclose()
    return taken, asked


async def test_a_game_seen_ending_is_snapshotted_as_it_ends(tmp_path: Path) -> None:
    during, after = (
        KICKOFF + timedelta(hours=3),
        KICKOFF + timedelta(hours=3, minutes=5),
    )

    taken, asked = await polled(tmp_path, Feed("in", "post"), during, after)

    snapshot = taken[GAME]
    assert snapshot.ended_at == snapshot.taken_at == after.timestamp()
    # The two teams' players, every coming week, and nobody else's.
    assert set(snapshot.players) == {1, 2}
    assert snapshot.players[2].position == KICKER
    assert snapshot.players[1].weeks == {
        WEEK + 1: (6.0, 2.0, 11.0),
        WEEK + 2: (5.0, 1.0, 10.0),
    }
    (pool,) = [one for one in asked if one.url.params.get("view") == "kona_player_info"]
    assert pool.url.path.endswith("/leaguedefaults/3")
    assert json.loads(pool.headers["X-Fantasy-Filter"])["players"][
        "filterStatsForTopScoringPeriodIds"
    ]["additionalValue"][:2] == [f"11{SEASON}{WEEK + 1}", f"11{SEASON}{WEEK + 2}"]


async def test_a_game_first_seen_over_is_left_without_one(tmp_path: Path) -> None:
    # Its end could be hours back, after ESPN's batch.
    later = KICKOFF + timedelta(hours=5)

    taken, asked = await polled(tmp_path, Feed("post", "post"), later, later)

    assert taken == {}
    assert not [
        one for one in asked if one.url.params.get("view") == "kona_player_info"
    ]


async def test_no_game_in_reach_of_its_end_asks_the_feed_nothing(
    tmp_path: Path,
) -> None:
    feed = Feed()

    taken, _ = await polled(
        tmp_path, feed, KICKOFF - timedelta(hours=1), KICKOFF + timedelta(days=1)
    )

    assert taken == {}
    assert feed.asked == []


async def test_the_feed_is_asked_by_date_without_credentials(tmp_path: Path) -> None:
    feed = Feed("in")

    await polled(tmp_path, feed, KICKOFF + timedelta(hours=1))

    (request,) = feed.asked
    assert "Cookie" not in request.headers
    assert request.url.params["dates"] == "20261011-20261011"


async def test_the_site_client_sends_the_library_user_agent() -> None:
    # The Site host refuses a browser's string sent from this library.
    client = open_site_client()

    assert client.headers["User-Agent"].startswith("python-httpx/")
    await client.aclose()
