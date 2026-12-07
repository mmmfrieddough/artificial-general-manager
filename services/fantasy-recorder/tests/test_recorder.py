"""The recorder missing a change, keeping one ESPN never made, giving up after a
failed read, or stopping, none of which anything would notice until the history
was read."""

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
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from fantasy_recorder import serve
from fantasy_state import (
    HISTORY_PATH_VARIABLE,
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    WEEK,
    history_path,
)

pytestmark = pytest.mark.anyio

YEAR = 2026
GAME_PATH = "/apis/v3/games/ffl"
TEMPLATE_PATH = f"{GAME_PATH}/seasons/{YEAR}/segments/0/leaguedefaults/3"
OWNED = {"percentOwned": 99.6, "percentStarted": 97.1, "percentChange": 0.02}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))
    monkeypatch.delenv(HISTORY_PATH_VARIABLE, raising=False)


def stat(stat_id: str, stats: dict[str, float]) -> dict[str, Any]:
    return {"id": stat_id, "stats": stats}


def player(
    player_id: int,
    *stats: dict[str, Any],
    status: str | None = "ACTIVE",
    owned: dict[str, float] | None = None,
) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "id": player_id,
        "fullName": f"Player {player_id}",
        "proTeamId": 3,
        "defaultPositionId": 2,
        "eligibleSlots": [2, 23],
        "lastNewsDate": 1796477428000,
        "stats": list(stats),
    }
    if status is not None:
        fields["injuryStatus"] = status
    if owned is not None:
        fields["ownership"] = owned
    return {"player": fields}


class Espn:
    """The game endpoint and the league template.

    Each template read takes the next of `templates`, a body or a status.
    """

    def __init__(self, *, week: int, templates: list[dict[str, Any] | int]) -> None:
        self.week = week
        self.templates = templates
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
        return httpx.Response(404)

    def to(self, path: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == path]


def connect(espn: Espn) -> Callable[[], EspnHttpClient]:
    return lambda: EspnHttpClient(
        credentials=None,
        # No retry, so each queued template answers one poll.
        policy=TransportPolicy(max_attempts=1),
        transport=httpx.MockTransport(espn),
    )


async def run(espn: Espn, *, polls: int = 1) -> list[float]:
    """Serve `polls` polls, returning each wait between them."""
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    await serve(anonymous=connect(espn), polls=polls, sleep=sleep)
    return waited


def warnings(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str | None]]:
    return [
        (record.getMessage(), getattr(record, "source", None))
        for record in caplog.records
        if record.name == "fantasy_recorder" and record.levelno >= logging.WARNING
    ]


def rows(table: str, columns: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(history_path())) as connection:
        return connection.execute(
            f"SELECT {columns} FROM {table} ORDER BY rowid"
        ).fetchall()


def attempts(source: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(history_path())) as connection:
        return connection.execute(
            "SELECT outcome, failure, season, scope, entries, changed FROM attempts"
            " WHERE source = ? ORDER BY id",
            (source,),
        ).fetchall()


async def test_a_read_keeps_every_projection_the_players_and_their_ownership() -> None:
    espn = Espn(
        week=17,
        templates=[
            {
                "players": [
                    player(
                        10,
                        stat(f"11{YEAR}17", {"58": 6.0, "23": 1.5, "53": 4.5}),
                        stat(f"11{YEAR}18", {"53": 4.0}),
                        stat(f"10{YEAR}", {"53": 70.0}),
                        stat(f"12{YEAR}", {"53": 8.5}),
                        # The week's result, which is no projection.
                        stat(f"01{YEAR}17", {"53": 9.0}),
                        status="QUESTIONABLE",
                        owned=OWNED,
                    ),
                    player(11, status=None),
                ]
            }
        ],
    )
    await run(espn)

    assert rows("projections", "season, player_id, split, week, stats") == [
        (YEAR, 10, WEEK, 17, '{"23":1.5,"53":4.5,"58":6.0}'),
        (YEAR, 11, WEEK, 17, None),
        (YEAR, 10, WEEK, 18, '{"53":4.0}'),
        (YEAR, 11, WEEK, 18, None),
        (YEAR, 10, SEASON, None, '{"53":70.0}'),
        (YEAR, 11, SEASON, None, None),
        (YEAR, 10, REST_OF_SEASON, None, '{"53":8.5}'),
        (YEAR, 11, REST_OF_SEASON, None, None),
    ]
    assert rows(
        "players",
        "season, player_id, name, pro_team_id, position_id, eligible_slots,"
        " injury_status, last_news_at",
    ) == [
        (YEAR, 10, "Player 10", 3, 2, "[2,23]", "QUESTIONABLE", 1796477428.0),
        (YEAR, 11, "Player 11", 3, 2, "[2,23]", None, 1796477428.0),
    ]
    assert rows("ownership", "season, player_id, ownership") == [
        (YEAR, 10, '{"percentChange":0.02,"percentOwned":99.6,"percentStarted":97.1}'),
        (YEAR, 11, None),
    ]
    assert attempts(TEMPLATE) == [("read", None, YEAR, '{"first_week": 17}', 2, 12)]
    # Every row from one read shares its attempt, which dates them all.
    assert {
        attempt
        for table in ("projections", "players", "ownership")
        for (attempt,) in rows(table, "attempt_id")
    } == {1}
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


async def test_only_what_changed_is_kept_again() -> None:
    projected = stat(f"11{YEAR}18", {"53": 4.0})
    empty = stat(f"11{YEAR}18", {})
    espn = Espn(
        week=18,
        templates=[
            {"players": [player(10, projected, owned=OWNED), player(11, empty)]},
            {"players": [player(10, projected, owned=OWNED), player(11, empty)]},
            {"players": [player(10, empty, status="OUT"), player(11, empty)]},
        ],
    )
    await run(espn, polls=3)

    # A record with no stat components is no projection.
    assert rows("projections", "attempt_id, player_id, split, week, stats") == [
        (1, 10, WEEK, 18, '{"53":4.0}'),
        (1, 11, WEEK, 18, None),
        (1, 10, SEASON, None, None),
        (1, 11, SEASON, None, None),
        (1, 10, REST_OF_SEASON, None, None),
        (1, 11, REST_OF_SEASON, None, None),
        (3, 10, WEEK, 18, None),
    ]
    assert rows("players", "attempt_id, player_id, injury_status") == [
        (1, 10, "ACTIVE"),
        (1, 11, "ACTIVE"),
        (3, 10, "OUT"),
    ]
    assert rows("ownership", "attempt_id, player_id") == [(1, 10), (1, 11), (3, 10)]
    assert [changed for *_, changed in attempts(TEMPLATE)] == [10, 0, 3]


async def test_a_failed_read_is_kept_and_the_loop_goes_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    espn = Espn(
        week=18,
        templates=[
            503,
            {"players": None},
            {"players": [player(10, stat(f"11{YEAR}18", {"53": 4.0}))]},
        ],
    )
    waited = await run(espn, polls=3)

    assert waited == [POLL_INTERVAL, POLL_INTERVAL]
    assert warnings(caplog) == [("read failed", TEMPLATE), ("read failed", TEMPLATE)]
    assert [(outcome, failure) for outcome, failure, *_ in attempts(TEMPLATE)] == [
        ("failed", "transport"),
        ("failed", "unreadable"),
        ("read", None),
    ]
    assert (10, WEEK, '{"53":4.0}') in rows("projections", "player_id, split, stats")


async def test_a_stop_closes_the_history_and_leaves_no_log_beside_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    espn = Espn(
        week=18,
        templates=[{"players": [player(10, stat(f"11{YEAR}18", {"53": 4.0}))]}],
    )
    polled = asyncio.Event()

    async def sleep(seconds: float) -> None:
        polled.set()
        await asyncio.sleep(3600)

    monkeypatch.setattr(
        fantasy_recorder,
        "serve",
        lambda: serve(anonymous=connect(espn), sleep=sleep),
    )
    stopping = asyncio.ensure_future(fantasy_recorder._until_stopped())
    await polled.wait()
    os.kill(os.getpid(), signal.SIGTERM)
    await stopping

    assert (10, WEEK, '{"53":4.0}') in rows("projections", "player_id, split, stats")
    assert not Path(f"{history_path()}-wal").exists()
