"""The recorder missing a change, keeping one ESPN never made, giving up after a
failed read, or stopping, none of which anything would notice until the history
was read."""

import asyncio
import json
import logging
import os
import signal
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import fantasy_recorder
import httpx
import pytest
from espn_fantasy import CredentialProvider, EspnCredentials
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from fantasy_recorder import SIMULATION_EVERY, serve
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    HISTORY_PATH_VARIABLE,
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    WEEK,
    Installation,
    history_path,
    install_credentials,
    install_profile,
    open_history,
    read_credentials,
)

pytestmark = pytest.mark.anyio

YEAR = 2026
LEAGUE = 9998887
SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
GAME_PATH = "/apis/v3/games/ffl"
TEMPLATE_PATH = f"{GAME_PATH}/seasons/{YEAR}/segments/0/leaguedefaults/3"
LEAGUE_PATH = f"{GAME_PATH}/seasons/{YEAR}/segments/0/leagues/{LEAGUE}"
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
    """The game endpoint, the league template and the league.

    Each template read takes the next of `templates`, and each league read the
    next of `simulations`, a body or a status.
    """

    def __init__(
        self,
        *,
        week: int,
        templates: list[dict[str, Any] | int],
        simulations: list[dict[str, Any] | int] | None = None,
    ) -> None:
        self.week = week
        self.templates = templates
        self.simulations = simulations or []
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
        queued = {TEMPLATE_PATH: self.templates, LEAGUE_PATH: self.simulations}
        if path in queued:
            body = queued[path].pop(0)
            if isinstance(body, int):
                return httpx.Response(body)
            return httpx.Response(200, json=body)
        return httpx.Response(404)

    def to(self, path: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == path]


def connect(
    espn: Espn, credentials: CredentialProvider | None = None
) -> Callable[[], EspnHttpClient]:
    return lambda: EspnHttpClient(
        credentials=credentials,
        # No retry, so each queued answer answers one poll, and a burst no
        # test's polls outrun, so none waits on the rate.
        policy=TransportPolicy(max_attempts=1, burst_requests=100),
        transport=httpx.MockTransport(espn),
    )


async def run(espn: Espn, *, polls: int = 1) -> list[float]:
    """Serve `polls` polls, returning each wait between them."""
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    await serve(
        anonymous=connect(espn),
        logged_in=connect(espn, read_credentials),
        polls=polls,
        sleep=sleep,
    )
    return waited


def bind() -> None:
    install_profile(Installation(season=YEAR, league_id=LEAGUE, team_id=1))
    install_credentials(EspnCredentials(swid=SWID, espn_s2="secret"))


def simulated(run_at: int, *titles: float) -> dict[str, Any]:
    """A run as ESPN sends it, at `run_at` milliseconds, with each team's title
    share in team id order."""
    return {
        "creationInfo": {"date": run_at},
        "simulationCount": 4000.0,
        "teams": [
            {"id": team, "championPct": title, "playoffByePct": 0.0, "playoffPct": 1.0}
            for team, title in enumerate(titles, start=1)
        ],
    }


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


async def test_a_bound_league_s_simulation_is_read_with_the_login_every_few_hours() -> (
    None
):
    bind()
    every = SIMULATION_EVERY // POLL_INTERVAL
    draft_day = simulated(1792303398650, 0.5, 0.5)
    espn = Espn(
        week=14,
        templates=[{"players": []} for _ in range(every + 1)],
        simulations=[
            {
                "scheduleSimulations": {
                    "currentResults": simulated(1796546437040, 0.32, 0.68),
                    "draftDayResults": draft_day,
                }
            },
            {
                "scheduleSimulations": {
                    "currentResults": simulated(1796589000000, 0.32, 0.68),
                    "draftDayResults": draft_day,
                }
            },
        ],
    )
    await run(espn, polls=every + 1)

    first, _ = espn.to(LEAGUE_PATH)
    assert dict(first.url.params) == {"view": "allon"}
    assert f"SWID={SWID}" in first.headers["cookie"]
    assert len(espn.to(TEMPLATE_PATH)) == every + 1
    # The draft's run is kept once, and each later run whatever its figures.
    assert rows("simulations", "attempt_id, team_id, run, run_at, results") == [
        (
            2,
            1,
            CURRENT,
            1796546437.04,
            '{"championPct":0.32,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            2,
            2,
            CURRENT,
            1796546437.04,
            '{"championPct":0.68,"id":2,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            2,
            1,
            DRAFT_DAY,
            1792303398.65,
            '{"championPct":0.5,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            2,
            2,
            DRAFT_DAY,
            1792303398.65,
            '{"championPct":0.5,"id":2,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        # Each poll between kept only a template attempt.
        (
            every + 3,
            1,
            CURRENT,
            1796589000.0,
            '{"championPct":0.32,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            every + 3,
            2,
            CURRENT,
            1796589000.0,
            '{"championPct":0.68,"id":2,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
    ]
    scope = json.dumps({"league_id": LEAGUE, "runs": [CURRENT, DRAFT_DAY]})
    assert attempts(SIMULATION) == [
        ("read", None, YEAR, scope, 4, 4),
        ("read", None, YEAR, scope, 4, 2),
    ]


async def test_no_league_makes_no_simulation_attempt() -> None:
    espn = Espn(week=14, templates=[{"players": []}])
    await run(espn)

    assert espn.to(LEAGUE_PATH) == []
    assert attempts(SIMULATION) == []
    assert len(attempts(TEMPLATE)) == 1


async def test_a_failed_simulation_read_waits_its_turn_like_any_other() -> None:
    """Retried every poll, a body that downloads but cannot be read would cost
    megabytes every five minutes until ESPN changed it back."""
    bind()
    every = SIMULATION_EVERY // POLL_INTERVAL
    espn = Espn(
        week=14,
        templates=[{"players": []} for _ in range(every + 1)],
        # A run with no time ESPN ran it, which the read cannot keep.
        simulations=[{"scheduleSimulations": {"currentResults": {"teams": []}}}, 503],
    )
    await run(espn, polls=every + 1)

    assert [(outcome, failure) for outcome, failure, *_ in attempts(SIMULATION)] == [
        ("failed", "unreadable"),
        ("failed", "transport"),
    ]


async def test_a_restart_keeps_each_sources_pace() -> None:
    """Otherwise every restart, and every pass of a crash loop, reads the
    simulation again at once with the installation's login."""
    bind()
    history = open_history()
    for source, ago in ((SIMULATION, 3600), (TEMPLATE, 2 * POLL_INTERVAL)):
        history.record_attempt(
            source=source,
            started_at=time.time() - ago,
            finished_at=time.time() - ago,
            outcome="read",
        )
    history.close()
    espn = Espn(week=14, templates=[{"players": []}])
    await run(espn)

    assert espn.to(LEAGUE_PATH) == []
    assert len(espn.to(TEMPLATE_PATH)) == 1
