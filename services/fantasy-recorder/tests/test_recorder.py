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
from fantasy_data import PageClient
from fantasy_recorder import SIMULATION_EVERY, serve
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    HISTORY_PATH_VARIABLE,
    INJURY_REPORT,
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
SCHEDULE_PATH = f"{GAME_PATH}/seasons/{YEAR}"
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


def schedule(*games: tuple[int, float]) -> dict[str, Any]:
    """ESPN's NFL season schedule with a game in each week named, kicking off
    that many seconds from now."""
    now = time.time()
    return {
        "settings": {
            "proTeams": [
                {
                    "id": 6,
                    "abbrev": "Dal",
                    "byeWeek": 10,
                    "proGamesByScoringPeriod": {
                        str(week): [
                            {
                                "id": 401_000 + week,
                                "scoringPeriodId": week,
                                "homeProTeamId": 21,
                                "awayProTeamId": 6,
                                "date": int((now + ahead) * 1000),
                                "startTimeTBD": False,
                                "validForLocking": True,
                            }
                        ]
                        for week, ahead in games
                    },
                }
            ]
        }
    }


class Espn:
    """The game endpoint, the NFL schedule, the league template and the league.

    Each template read takes the next of `templates`, and each league read the
    next of `simulations`, a body or a status. The schedule has no game ahead
    unless one is given.
    """

    def __init__(
        self,
        *,
        week: int,
        templates: list[dict[str, Any] | int],
        simulations: list[dict[str, Any] | int] | None = None,
        games: dict[str, Any] | None = None,
    ) -> None:
        self.week = week
        self.templates = templates
        self.simulations = simulations or []
        self.games = games or schedule()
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
        if path == SCHEDULE_PATH:
            return httpx.Response(200, json=self.games)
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
        policy=TransportPolicy(max_attempts=1, burst_requests=1000),
        transport=httpx.MockTransport(espn),
    )


class Nfl:
    """NFL.com's weekly injury report: each week's address serves the next of
    its pages, keeping the last, and a week with none redirects to the current
    week's, as a week NFL.com has not reached yet does."""

    def __init__(self, *, current: int, pages: dict[int, list[str]]) -> None:
        self.current = current
        self.pages = pages
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        week = int(request.url.path.lower().rsplit("reg", 1)[1])
        queue = self.pages.get(week)
        if not queue:
            location = f"/injuries/league/{YEAR}/reg{self.current}"
            return httpx.Response(302, headers={"Location": location})
        page = queue.pop(0) if len(queue) > 1 else queue[0]
        if page.isdigit():
            return httpx.Response(int(page))
        return httpx.Response(200, text=page)

    def weeks(self) -> list[str]:
        return [request.url.path for request in self.requests]


def pages(nfl: Nfl) -> Callable[[], PageClient]:
    return lambda: PageClient(
        httpx.AsyncClient(transport=httpx.MockTransport(nfl), follow_redirects=False)
    )


def club(abbreviation: str, nickname: str, *rows: str) -> tuple[str, str, str]:
    """A club on the page with a table of these rows, which may be none."""
    return abbreviation, nickname, "<table>" + "".join(rows) + "</table>"


def awaited(abbreviation: str, nickname: str) -> tuple[str, str, str]:
    return abbreviation, nickname, ""


def report(week: int, *clubs: tuple[str, str, str]) -> str:
    """NFL.com's page for `week`, reduced to what the report's parser keys on."""
    strip = "".join(
        f'<span class="nfl-c-matchup-strip__team-abbreviation">{abbreviation}</span>'
        f'<a class="nfl-c-matchup-strip__team-fullname">{nickname}</a>'
        for abbreviation, nickname, _ in clubs
    )
    filings = "".join(
        f'<div class="d3-o-section-sub-title"><span>{nickname}</span></div>{table}'
        for _, nickname, table in clubs
    )
    return (
        f'<select><option value="/injuries/league/{YEAR}/reg{week}" selected>'
        "</option></select>"
        f'<div class="nfl-o-injury-report__wrap">{strip}{filings}</div>'
    )


def row(slug: str, name: str, *cells: str) -> str:
    """A player's row: position, injury, practice and game status."""
    return (
        f'<tr><td><a href="/players/{slug}/">{name}</a></td>'
        + "".join(f"<td>{cell}</td>" for cell in cells)
        + "</tr>"
    )


async def run(espn: Espn, *, polls: int = 1, nfl: Nfl | None = None) -> list[float]:
    """Serve `polls` polls, returning each wait between them."""
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    await serve(
        anonymous=connect(espn),
        logged_in=connect(espn, read_credentials),
        pages=pages(nfl or Nfl(current=1, pages={})),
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


def attempt_ids(source: str) -> list[int]:
    with closing(sqlite3.connect(history_path())) as connection:
        return [
            attempt
            for (attempt,) in connection.execute(
                "SELECT id FROM attempts WHERE source = ? ORDER BY id", (source,)
            )
        ]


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
    first, _, third = attempt_ids(TEMPLATE)

    # A record with no stat components is no projection.
    assert rows("projections", "attempt_id, player_id, split, week, stats") == [
        (first, 10, WEEK, 18, '{"53":4.0}'),
        (first, 11, WEEK, 18, None),
        (first, 10, SEASON, None, None),
        (first, 11, SEASON, None, None),
        (first, 10, REST_OF_SEASON, None, None),
        (first, 11, REST_OF_SEASON, None, None),
        (third, 10, WEEK, 18, None),
    ]
    assert rows("players", "attempt_id, player_id, injury_status") == [
        (first, 10, "ACTIVE"),
        (first, 11, "ACTIVE"),
        (third, 10, "OUT"),
    ]
    assert rows("ownership", "attempt_id, player_id") == [
        (first, 10),
        (first, 11),
        (third, 10),
    ]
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
        lambda: serve(
            anonymous=connect(espn), pages=pages(Nfl(current=1, pages={})), sleep=sleep
        ),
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
    first_run, later_run = attempt_ids(SIMULATION)
    # It comes on the poll its pace sets, after that poll's template read.
    assert len([a for a in attempt_ids(TEMPLATE) if a < later_run]) == every + 1

    first, _ = espn.to(LEAGUE_PATH)
    assert dict(first.url.params) == {"view": "allon"}
    assert f"SWID={SWID}" in first.headers["cookie"]
    assert len(espn.to(TEMPLATE_PATH)) == every + 1
    # The draft's run is kept once, and each later run whatever its figures.
    assert rows("simulations", "attempt_id, team_id, run, run_at, results") == [
        (
            first_run,
            1,
            CURRENT,
            1796546437.04,
            '{"championPct":0.32,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            first_run,
            2,
            CURRENT,
            1796546437.04,
            '{"championPct":0.68,"id":2,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            first_run,
            1,
            DRAFT_DAY,
            1792303398.65,
            '{"championPct":0.5,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            first_run,
            2,
            DRAFT_DAY,
            1792303398.65,
            '{"championPct":0.5,"id":2,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            later_run,
            1,
            CURRENT,
            1796589000.0,
            '{"championPct":0.32,"id":1,"playoffByePct":0.0,"playoffPct":1.0}',
        ),
        (
            later_run,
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


LAMB = row(
    "ceedee-lamb",
    "CeeDee Lamb",
    "WR",
    "Ankle",
    "Limited Participation in Practice",
    "Questionable",
)
LAMB_KEPT = (
    '{"ceedee-lamb":["CeeDee Lamb","WR","Ankle",'
    '"Limited Participation in Practice","Questionable"]}'
)
DAY = 86400


async def test_each_club_s_filing_is_kept_for_every_week_with_a_kickoff_ahead() -> None:
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        # Week 13's last game has kicked off and week 15's first is past the
        # week ahead, so neither page is read.
        games=schedule((13, -DAY), (14, 2 * DAY), (15, 9 * DAY)),
    )
    nfl = Nfl(
        current=14,
        pages={
            14: [report(14, club("DAL", "Cowboys", LAMB), awaited("PHI", "Eagles"))]
        },
    )
    await run(espn, nfl=nfl)

    assert nfl.weeks() == [f"/injuries/league/{YEAR}/REG14"]
    # A club that has not filed is kept as nothing, which a later filing differs
    # from.
    assert rows("injury_reports", "season, week, club, filing") == [
        (YEAR, 14, "DAL", LAMB_KEPT),
        (YEAR, 14, "PHI", None),
    ]
    assert attempts(INJURY_REPORT) == [
        ("read", None, YEAR, '{"weeks": {"14": "published"}}', 1, 2)
    ]


async def test_a_week_not_reached_yet_keeps_nothing_and_a_new_filing_is_kept() -> None:
    espn = Espn(
        week=14,
        templates=[{"players": []}, {"players": []}],
        games=schedule((14, DAY), (15, 5 * DAY)),
    )
    first = report(14, club("DAL", "Cowboys", LAMB), awaited("PHI", "Eagles"))
    brown = row("aj-brown", "A.J. Brown", "WR", "Hamstring", "", "Out")
    filed = report(14, club("DAL", "Cowboys", LAMB), club("PHI", "Eagles", brown))
    nfl = Nfl(current=14, pages={14: [first, filed]})
    await run(espn, polls=2, nfl=nfl)
    first_read, second_read = attempt_ids(INJURY_REPORT)

    # Week 15's address redirects to week 14's until NFL.com reaches it, and
    # the page it leads to is not downloaded again.
    assert nfl.weeks() == 2 * [
        f"/injuries/league/{YEAR}/REG14",
        f"/injuries/league/{YEAR}/REG15",
    ]
    assert rows("injury_reports", "attempt_id, week, club, filing") == [
        (first_read, 14, "DAL", LAMB_KEPT),
        (first_read, 14, "PHI", None),
        (
            second_read,
            14,
            "PHI",
            '{"aj-brown":["A.J. Brown","WR","Hamstring","","Out"]}',
        ),
    ]
    scope = '{"weeks": {"14": "published", "15": "not_published"}}'
    assert attempts(INJURY_REPORT) == [
        ("read", None, YEAR, scope, 1, 2),
        ("read", None, YEAR, scope, 2, 1),
    ]


async def test_with_no_kickoff_ahead_the_report_is_not_due_and_no_page_is_read() -> (
    None
):
    espn = Espn(week=18, templates=[{"players": []}], games=schedule((18, -DAY)))
    nfl = Nfl(current=18, pages={18: [report(18, club("DAL", "Cowboys", LAMB))]})
    await run(espn, nfl=nfl)

    assert nfl.requests == []
    assert attempts(INJURY_REPORT) == [("not_due", None, None, None, None, 0)]


async def test_a_page_that_fails_or_is_not_the_report_fails_the_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A page that changed shape would otherwise read as a week nobody filed."""
    espn = Espn(
        week=14,
        templates=[{"players": []}, {"players": []}],
        games=schedule((14, DAY)),
    )
    nfl = Nfl(current=14, pages={14: ["503", "<html><body>Not found</body></html>"]})
    await run(espn, polls=2, nfl=nfl)

    assert [(outcome, failure) for outcome, failure, *_ in attempts(INJURY_REPORT)] == [
        ("failed", "transport"),
        ("failed", "unreadable"),
    ]
    assert warnings(caplog) == [
        ("read failed", INJURY_REPORT),
        ("read failed", INJURY_REPORT),
    ]
    assert rows("injury_reports", "week") == []
