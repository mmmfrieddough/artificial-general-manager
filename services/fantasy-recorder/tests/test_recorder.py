"""The recorder missing a change, keeping one ESPN never made, or stopping, none
of which anything would notice until the history was read."""

import asyncio
import json
import logging
import os
import signal
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import fantasy_recorder
import httpx
import pytest
from espn_fantasy import CredentialProvider, EspnCredentials
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from fantasy_recorder import serve
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    POLL_INTERVAL,
    PROFILE_PATH_VARIABLE,
    PROJECTION_HISTORY_PATH_VARIABLE,
    REST_OF_SEASON,
    SEASON,
    STATE_DIR_VARIABLE,
    Installation,
    install_credentials,
    install_profile,
    projection_history_path,
    read_credentials,
)

pytestmark = pytest.mark.anyio

YEAR = 2026
LEAGUE_ID = 9998887
PAIR = EspnCredentials(swid="{SWID}", espn_s2="S2")
GAME_PATH = "/apis/v3/games/ffl"
TEMPLATE_PATH = f"{GAME_PATH}/seasons/{YEAR}/segments/0/leaguedefaults/3"
LEAGUE_PATH = f"{GAME_PATH}/seasons/{YEAR}/segments/0/leagues/{LEAGUE_ID}"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))
    for variable in (
        PROFILE_PATH_VARIABLE,
        CREDENTIALS_PATH_VARIABLE,
        PROJECTION_HISTORY_PATH_VARIABLE,
    ):
        monkeypatch.delenv(variable, raising=False)


def bind() -> None:
    install_profile(Installation(season=YEAR, league_id=LEAGUE_ID, team_id=1))
    install_credentials(PAIR)


def stat(stat_id: str, points: float, stats: dict[str, float]) -> dict[str, Any]:
    return {"id": stat_id, "appliedTotal": points, "stats": stats}


def player(
    player_id: int, *stats: dict[str, Any], status: str | None = "ACTIVE"
) -> dict[str, Any]:
    fields: dict[str, Any] = {"id": player_id, "proTeamId": 3, "stats": list(stats)}
    if status is not None:
        fields["injuryStatus"] = status
    return {"player": fields}


class Espn:
    """The game endpoint, the league template, and a league's ratings.

    Each template read takes the next of `templates`, a body or a status.
    """

    def __init__(
        self,
        *,
        week: int,
        templates: list[dict[str, Any] | int],
        ratings: int = 200,
    ) -> None:
        self.week = week
        self.templates = templates
        self.ratings = ratings
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == GAME_PATH:
            return httpx.Response(
                200,
                json={
                    "currentSeason": {
                        "id": YEAR,
                        "currentScoringPeriod": {"id": self.week},
                    }
                },
            )
        if path == TEMPLATE_PATH:
            body = self.templates.pop(0)
            if isinstance(body, int):
                return httpx.Response(body)
            return httpx.Response(200, json=body)
        if path == LEAGUE_PATH and self.ratings == 200:
            week = int(request.url.params["scoringPeriodId"])
            return httpx.Response(
                200, json={"positionAgainstOpponent": {"rank": week, "average": 17.5}}
            )
        if path == LEAGUE_PATH:
            return httpx.Response(self.ratings)
        return httpx.Response(404)

    def to(self, path: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == path]


def connect(
    espn: Espn, credentials: CredentialProvider | None
) -> Callable[[], EspnHttpClient]:
    return lambda: EspnHttpClient(
        credentials=credentials,
        # No retry, so each queued template answers one poll.
        policy=TransportPolicy(max_attempts=1),
        transport=httpx.MockTransport(espn),
    )


async def run(espn: Espn, *, polls: int = 1) -> list[float]:
    """Serve `polls` polls, returning each wait between them."""
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    await serve(
        anonymous=connect(espn, None),
        member=connect(espn, read_credentials),
        polls=polls,
        sleep=sleep,
    )
    return waited


def warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "fantasy_recorder" and record.levelno >= logging.WARNING
    ]


def rows(table: str, columns: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(projection_history_path())) as connection:
        return connection.execute(
            f"SELECT {columns} FROM {table} ORDER BY rowid"
        ).fetchall()


async def test_a_poll_keeps_each_week_the_season_and_the_rest_of_season() -> None:
    espn = Espn(
        week=17,
        templates=[
            {
                "players": [
                    player(
                        10,
                        stat(f"11{YEAR}17", 12.5, {"58": 6.0, "23": 1.5, "53": 4.5}),
                        stat(f"11{YEAR}18", 11.0, {"53": 4.0}),
                        stat(f"10{YEAR}", 210.0, {"53": 70.0}),
                        stat(f"12{YEAR}", 23.5, {"53": 8.5}),
                        # The week's result, which is no projection.
                        stat(f"01{YEAR}17", 30.0, {"53": 9.0}),
                        status="QUESTIONABLE",
                    ),
                    player(11, status=None),
                ]
            }
        ],
    )
    await run(espn)

    assert rows(
        "projections", "season, scoring_period, player_id, points, pro_team_id, stats"
    ) == [
        (YEAR, 17, 10, 12.5, 3, '{"23":1.5,"53":4.5,"58":6.0}'),
        (YEAR, 18, 10, 11.0, 3, '{"53":4.0}'),
        (YEAR, SEASON, 10, 210.0, 3, '{"53":70.0}'),
        (YEAR, REST_OF_SEASON, 10, 23.5, 3, '{"53":8.5}'),
    ]
    assert rows("polls", "season, scoring_period, players") == [
        (YEAR, 17, 2),
        (YEAR, 18, 2),
        (YEAR, SEASON, 2),
        (YEAR, REST_OF_SEASON, 2),
    ]
    assert rows("statuses", "season, player_id, injury_status") == [
        (YEAR, 10, "QUESTIONABLE")
    ]
    [template] = espn.to(TEMPLATE_PATH)
    assert dict(template.url.params) == {
        "view": "kona_player_info",
        "scoringPeriodId": "17",
    }
    assert json.loads(template.headers["x-fantasy-filter"]) == {
        "players": {
            "filterStatsForTopScoringPeriodIds": {
                "value": 1,
                "additionalValue": [
                    f"11{YEAR}17",
                    f"11{YEAR}18",
                    f"10{YEAR}",
                    f"12{YEAR}",
                ],
            }
        }
    }
    # One time for the whole poll, which is what dates a change after a gap.
    stamps = {stamp for (stamp,) in rows("polls", "polled_at")}
    assert stamps == {stamp for (stamp,) in rows("projections", "seen_at")}
    assert len(stamps) == 1


async def test_a_record_without_stat_components_is_no_projection() -> None:
    projected = stat(f"11{YEAR}18", 9.5, {"53": 4.0})
    empty = stat(f"11{YEAR}18", 0.0, {})
    espn = Espn(
        week=18,
        templates=[
            {"players": [player(10, projected), player(11, empty)]},
            {"players": [player(10, empty), player(11, empty)]},
        ],
    )
    await run(espn, polls=2)

    assert rows("projections", "scoring_period, player_id, points, stats") == [
        (18, 10, 9.5, '{"53":4.0}'),
        (18, 10, None, None),
    ]


@pytest.mark.parametrize(("profile", "credentials"), [(False, True), (True, False)])
async def test_ratings_need_a_league_and_its_credentials(
    profile: bool, credentials: bool, caplog: pytest.LogCaptureFixture
) -> None:
    if profile:
        install_profile(Installation(season=YEAR, league_id=LEAGUE_ID, team_id=1))
    if credentials:
        install_credentials(PAIR)
    espn = Espn(week=18, templates=[{"players": [player(10)]}])
    await run(espn)

    assert espn.to(LEAGUE_PATH) == []
    assert rows("ratings", "*") == []
    assert rows("statuses", "player_id, injury_status") == [(10, "ACTIVE")]
    assert warnings(caplog) == []


@pytest.mark.parametrize(("week", "rated"), [(3, [3, 4, 5, 6]), (17, [17, 18])])
async def test_a_bound_installation_keeps_its_league_ratings(
    week: int, rated: list[int]
) -> None:
    bind()
    espn = Espn(week=week, templates=[{"players": [player(10)]}] * 2)
    await run(espn, polls=2)

    reads = espn.to(LEAGUE_PATH)
    assert [int(read.url.params["scoringPeriodId"]) for read in reads] == rated * 2
    assert all(read.url.params["view"] == "mPositionalRatings" for read in reads)
    assert all(read.headers["cookie"] == "SWID={SWID}; espn_s2=S2" for read in reads)
    # The member's cookie goes on the league's reads alone, never the template's.
    anonymous = espn.to(GAME_PATH) + espn.to(TEMPLATE_PATH)
    assert anonymous
    assert all("cookie" not in read.headers for read in anonymous)
    assert rows("ratings", "season, scoring_period, ratings") == [
        (YEAR, rated_week, f'{{"average":17.5,"rank":{rated_week}}}')
        for rated_week in rated
    ]


async def test_refused_ratings_still_keep_the_projections(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="fantasy_recorder")
    bind()
    espn = Espn(
        week=18,
        templates=[
            {
                "players": [
                    player(10, stat(f"11{YEAR}18", 9.5, {"53": 4.0}), status="OUT")
                ]
            }
        ],
        ratings=401,
    )
    await run(espn)

    assert rows("projections", "scoring_period, player_id, points") == [(18, 10, 9.5)]
    assert rows("statuses", "player_id, injury_status") == [(10, "OUT")]
    assert rows("ratings", "*") == []
    # Its own records only: another suite's logging setup lets the transport's
    # records through to the capture too.
    own = [record for record in caplog.records if record.name == "fantasy_recorder"]
    assert [record.getMessage() for record in own] == ["ratings unread", "polled"]
    summary = vars(own[-1])
    assert summary["projections_changed"] == 1
    assert summary["statuses_changed"] == 1
    assert summary["ratings_changed"] is None


async def test_a_failed_template_read_does_not_end_the_loop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    espn = Espn(
        week=18,
        templates=[
            503,
            {"players": None},
            {"players": [player(10, stat(f"11{YEAR}18", 9.5, {"53": 4.0}))]},
        ],
    )
    waited = await run(espn, polls=3)

    assert waited == [POLL_INTERVAL, POLL_INTERVAL]
    assert warnings(caplog) == ["poll failed", "poll failed"]
    assert rows("projections", "scoring_period, player_id, points") == [(18, 10, 9.5)]
    assert rows("polls", "scoring_period") == [(18,), (SEASON,), (REST_OF_SEASON,)]


async def test_a_stop_closes_the_history_and_leaves_no_log_beside_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    espn = Espn(
        week=18,
        templates=[{"players": [player(10, stat(f"11{YEAR}18", 9.5, {"53": 4.0}))]}],
    )
    polled = asyncio.Event()

    async def sleep(seconds: float) -> None:
        polled.set()
        await asyncio.sleep(3600)

    monkeypatch.setattr(
        fantasy_recorder,
        "serve",
        lambda: serve(
            anonymous=connect(espn, None),
            member=connect(espn, read_credentials),
            sleep=sleep,
        ),
    )
    stopping = asyncio.ensure_future(fantasy_recorder._until_stopped())
    await polled.wait()
    os.kill(os.getpid(), signal.SIGTERM)
    await stopping

    assert rows("projections", "player_id, points") == [(10, 9.5)]
    assert not Path(f"{projection_history_path()}-wal").exists()
