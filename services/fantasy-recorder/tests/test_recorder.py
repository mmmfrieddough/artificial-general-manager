"""The recorder missing a change, keeping one ESPN never made, giving up after a
failed read, or stopping, none of which anything would notice until the history
was read."""

import asyncio
import copy
import hashlib
import json
import logging
import os
import signal
import sqlite3
import sys
import time
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import fantasy_recorder
import httpx
import pytest
from espn_fantasy import CredentialProvider, EspnCredentials, NflSeasonSchedule
from espn_fantasy.nfl_games import parse_nfl_season_schedule
from espn_fantasy.transport import (
    CACHE_SOURCE,
    EspnHttpClient,
    ReadCache,
    TransportPolicy,
)
from fantasy_data import (
    LiveGames,
    PageClient,
    SourceUnreachableError,
    parse_live_games,
)
from fantasy_recorder import (
    HEARD_EVERY,
    LIST_BEHIND,
    PLAYS_FOR,
    REREAD,
    SIMULATION_EVERY,
    serve,
)
from fantasy_state import (
    ACTIVITY,
    CURRENT,
    DRAFT_DAY,
    HEADLINES,
    HISTORY_PATH_VARIABLE,
    INACTIVES,
    INJURY_LISTINGS,
    INJURY_REPORT,
    LIVE,
    MATCHUPS,
    NFL_CLUB,
    NFL_GAME,
    NFL_TRANSACTIONS,
    PLAYS,
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    WEATHER,
    WEEK,
    Installation,
    SqliteHistory,
    history_path,
    install_credentials,
    install_profile,
    nfl_schedule_at,
    open_history,
    open_read_cache,
    read_credentials,
)
from fantasy_state import LEAGUE as LEAGUE_SOURCE

sys.path.append(
    str(Path(__file__).resolve().parents[3] / "packages" / "fantasy-data" / "tests")
)

import fixtures
import headline_fixtures
import inactive_fixtures
import listing_fixtures
import live_fixtures
import play_fixtures
import site_fixtures

pytestmark = pytest.mark.anyio

YEAR = 2026
LEAGUE = 9998887
SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
GAME_PATH = "/apis/v3/games/ffl"
SCHEDULE_PATH = f"{GAME_PATH}/seasons/{YEAR}"
SCOREBOARD_PATH = "/apis/site/v2/sports/football/nfl/scoreboard"
FORD_FIELD = 3727
LAMBEAU_FIELD = 3798
SOFI_STADIUM = 7065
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
    droppable: bool = True,
) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "id": player_id,
        "fullName": f"Player {player_id}",
        "proTeamId": 3,
        "defaultPositionId": 2,
        "eligibleSlots": [2, 23],
        "lastNewsDate": 1796477428000,
        "droppable": droppable,
        "stats": list(stats),
    }
    if status is not None:
        fields["injuryStatus"] = status
    if owned is not None:
        fields["ownership"] = owned
    return {"player": fields}


def schedule(*games: tuple[int, float] | tuple[int, float, int]) -> dict[str, Any]:
    """ESPN's NFL season schedule with each game named by its week and how
    many seconds from now it kicks off, under the id given or 401000 plus its
    week, each between clubs of its own."""
    now = time.time()
    weeks: dict[str, list[dict[str, Any]]] = {}
    for index, (week, ahead, *named) in enumerate(games):
        weeks.setdefault(str(week), []).append(
            {
                "id": named[0] if named else 401_000 + week,
                "scoringPeriodId": week,
                "homeProTeamId": 100 + index,
                "awayProTeamId": 200 + index,
                "date": int((now + ahead) * 1000),
                "startTimeTBD": False,
                "validForLocking": True,
            }
        )
    return {
        "settings": {
            "proTeams": [
                {
                    "id": 6,
                    "abbrev": "Dal",
                    "byeWeek": 10,
                    "proGamesByScoringPeriod": weeks,
                }
            ]
        }
    }


class Espn:
    """The game endpoint, the NFL schedule and scoreboard, the league template
    and the league.

    Each template read takes the next of `templates`, and each simulation read
    the next of `simulations`, a body or a status. `league` answers every other
    read of the league. The schedule has no game ahead unless one is given. The
    scoreboard puts each of its games at its venue in `venues`, as ESPN's venue
    id and indoor flag, or under a dome where `venues` has no entry for it, and
    leaves out a game whose entry is `None`. A week in `scoreboards` answers
    with that status instead.
    """

    def __init__(
        self,
        *,
        week: int,
        templates: list[dict[str, Any] | int],
        simulations: list[dict[str, Any] | int] | None = None,
        games: dict[str, Any] | None = None,
        venues: Mapping[int, tuple[int | None, bool | None] | None] | None = None,
        scoreboards: Mapping[int, int] | None = None,
        league: "League | None" = None,
    ) -> None:
        self.week = week
        self.templates = templates
        self.simulations = simulations or []
        self.league = league or League()
        self.games = games or schedule()
        self.venues = venues or {}
        self.scoreboards = scoreboards or {}
        self.requests: list[httpx.Request] = []

    def scoreboard(self, week: int) -> dict[str, Any]:
        events = []
        for team in self.games["settings"]["proTeams"]:
            for game in team["proGamesByScoringPeriod"].get(str(week), []):
                venue = self.venues.get(game["id"], (FORD_FIELD, True))
                if venue is None:
                    continue
                venue_id, indoor = venue
                competition = (
                    {}
                    if venue_id is None
                    else {"venue": {"id": str(venue_id), "indoor": indoor}}
                )
                events.append(
                    {
                        "id": str(game["id"]),
                        "status": {"type": {"completed": False}},
                        "competitions": [competition],
                    }
                )
        return {"events": events}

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
        if path == SCOREBOARD_PATH:
            params = request.url.params
            if (params["seasontype"], params["dates"]) != ("2", str(YEAR)):
                return httpx.Response(404)
            week = int(params["week"])
            if week in self.scoreboards:
                return httpx.Response(self.scoreboards[week])
            return httpx.Response(200, json=self.scoreboard(week))
        if path.startswith(LEAGUE_PATH) and "allon" not in request.url.params.get_list(
            "view"
        ):
            return self.league(request)
        queued = {TEMPLATE_PATH: self.templates, LEAGUE_PATH: self.simulations}
        if path in queued:
            body = queued[path].pop(0)
            if isinstance(body, int):
                return httpx.Response(body)
            return httpx.Response(200, json=body)
        return httpx.Response(404)

    def to(self, path: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == path]

    def simulation_reads(self) -> list[httpx.Request]:
        return [
            request
            for request in self.to(LEAGUE_PATH)
            if "allon" in request.url.params.get_list("view")
        ]


CLEARS = 1797408000000
"""When ESPN's next waiver run clears a player, in its milliseconds."""


def team(team_id: int) -> dict[str, Any]:
    """A team as `mTeam` gives it, with the fields the record leaves out."""
    return {
        "id": team_id,
        "name": f"Team {team_id}",
        "waiverRank": team_id,
        "record": {"overall": {"wins": 9, "losses": 4}},
        "owners": [SWID],
        "primaryOwner": SWID,
        "draftStrategy": {"draftList": [1, 2]},
        "logo": "https://example.invalid/logo.png",
    }


def entry(player_id: int, slot: int) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "lineupSlotId": slot,
        "acquisitionType": "DRAFT",
        "status": "NORMAL",
        "playerPoolEntry": {
            "player": {"id": player_id, "stats": [{"appliedTotal": 1}]},
            "lineupLocked": False,
            "rosterLocked": False,
            "tradeLocked": False,
        },
    }


def move(
    transaction_id: str,
    team_id: int,
    *,
    kind: str = "ROSTER",
    item: str = "LINEUP",
    to_team: int | None = None,
    status: str = "EXECUTED",
) -> dict[str, Any]:
    """A transaction as the history lists it, moving player 102."""
    return {
        "id": transaction_id,
        "teamId": team_id,
        "type": kind,
        "status": status,
        "executionType": "EXECUTE",
        "scoringPeriodId": 14,
        "proposedDate": 1797292800000,
        "bidAmount": 0,
        "isLeagueManager": False,
        "memberId": SWID,
        "items": [
            {
                "playerId": 102,
                "type": item,
                "fromTeamId": team_id,
                "toTeamId": team_id if to_team is None else to_team,
                "fromLineupSlotId": 2,
                "toLineupSlotId": 20,
            }
        ],
    }


def settings_topic(topic_id: str, posted: int) -> dict[str, Any]:
    """The league's veto votes going from 4 to 3, as the feed files it."""
    signed = {"author": SWID, "date": posted, "creationInfo": {"source": SWID}}
    return {
        **signed,
        "id": topic_id,
        "type": "ACTIVITY_SETTINGS",
        "lastUpdateInfo": {"source": SWID},
        "messages": [
            {**signed, "id": f"{topic_id}-m", "messageTypeId": 177, "from": 4, "to": 3}
        ],
    }


class League:
    """The bound league as ESPN answers its views, read as it stands when
    asked, which a test changes between polls. Each read is noted in `asked`
    by its views joined with `+`. A read noted as a key of `failing` answers
    with that key's status. An answer carries an ETag of its body, and a read
    sent with the one it still matches is answered `304` and noted in
    `confirmed` too."""

    def __init__(self) -> None:
        self.period = 14
        self.transaction_period = 14
        self.run = 1
        self.teams = {1: team(1), 2: team(2)}
        self.transactions: dict[int, list[dict[str, Any]]] = {}
        self.pending: list[dict[str, Any]] = []
        self.rosters = {1: [entry(101, 20), entry(102, 2)], 2: [entry(201, 0)]}
        self.waivers = [301]
        self.matchups = [
            {
                "id": 1,
                "matchupPeriodId": 14,
                "home": {
                    "teamId": 1,
                    "totalPoints": 0.0,
                    "rosterForCurrentScoringPeriod": {},
                },
                "away": {"teamId": 2, "totalPoints": 0.0},
                "winner": "UNDECIDED",
            }
        ]
        self.feed = [settings_topic("topic-1", CLEARS)]
        self.failing: dict[str, int] = {}
        self.asked: list[str] = []
        self.confirmed: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        answer = self._answer(request)
        if answer.status_code != 200:
            return answer
        tag = f'"{hashlib.sha256(answer.content).hexdigest()}"'
        if request.headers.get("If-None-Match") == tag:
            self.confirmed.append(self.asked[-1])
            return httpx.Response(304)
        return httpx.Response(
            200,
            content=answer.content,
            headers={"ETag": tag, "Content-Type": "application/json"},
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        asked = "+".join(views)
        self.asked.append(asked)
        if asked in self.failing:
            return httpx.Response(self.failing[asked])
        body: dict[str, Any]
        if "mSettings" in views:
            body = {
                "scoringPeriodId": self.period,
                "settings": {"name": "League", "scoringSettings": {"scoringItems": []}},
                "status": {
                    "firstScoringPeriod": 1,
                    "transactionScoringPeriod": self.transaction_period,
                    "waiverLastExecutionDate": self.run,
                },
                "teams": list(self.teams.values()),
                "members": [{"id": SWID, "firstName": "Pat"}],
            }
            period = self.period
            if self.pending:
                body["pendingTransactions"] = self.pending
        elif views == ["mTransactions2"]:
            body = {}
            period = int(request.url.params["scoringPeriodId"])
        elif views == ["mMatchup"]:
            return httpx.Response(
                200,
                json={
                    "teams": [
                        {"id": team_id, "roster": {"entries": entries}}
                        for team_id, entries in self.rosters.items()
                    ]
                },
            )
        elif views == ["kona_player_info"]:
            return httpx.Response(
                200,
                json={
                    "players": [
                        {
                            "id": player_id,
                            "status": "WAIVERS",
                            "waiverProcessDate": CLEARS,
                            "ratings": {"0": {"totalRating": 1.0}},
                            "player": {"id": player_id},
                        }
                        for player_id in self.waivers
                    ]
                },
            )
        elif views == ["mMatchupScore"]:
            return httpx.Response(
                200,
                json={
                    "status": {"currentMatchupPeriod": 14},
                    "schedule": self.matchups,
                },
            )
        elif views == ["kona_league_communication"]:
            return httpx.Response(200, json={"topics": self.feed})
        else:
            return httpx.Response(404)
        if self.transactions.get(period):
            body["transactions"] = self.transactions[period]
        return httpx.Response(200, json=body)


def connect(
    espn: Espn,
    credentials: CredentialProvider | None = None,
    cache: ReadCache | None = None,
) -> Callable[[], EspnHttpClient]:
    return lambda: EspnHttpClient(
        credentials=credentials,
        cache=cache,
        # No retry, so each queued answer answers one poll, and a burst no
        # test's polls outrun, so none waits on the rate.
        policy=TransportPolicy(max_attempts=1, burst_requests=1000),
        transport=httpx.MockTransport(espn),
    )


class Nfl:
    """NFL.com's weekly injury report: each week's address serves the next of
    its pages, a body or a status, and a week with none redirects to week 1's,
    as a week NFL.com has not reached yet redirects to the current week's.
    `articles` are other addresses it serves as given, the sitemap among them."""

    def __init__(
        self,
        pages: dict[int, list[str | int]] | None = None,
        articles: dict[str, str] | None = None,
    ) -> None:
        self.pages = pages or {}
        self.articles = articles or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path in self.articles:
            return httpx.Response(200, text=self.articles[request.url.path])
        week = int(request.url.path.lower().rsplit("reg", 1)[1])
        if week not in self.pages:
            location = f"/injuries/league/{YEAR}/reg1"
            return httpx.Response(302, headers={"Location": location})
        page = self.pages[week].pop(0)
        if isinstance(page, int):
            return httpx.Response(page)
        return httpx.Response(200, text=page)

    def weeks(self) -> list[str]:
        return [request.url.path for request in self.requests]


class Meteo:
    """Open-Meteo: each read of a model's runs takes the next of its `runs`, as
    when the run began and when it was available, a body as given, or a
    status, and each forecast read the next of `forecasts`, a body as JSON or
    as given, or a status."""

    def __init__(
        self,
        *,
        runs: Mapping[str, list[tuple[float, float] | str | int]] | None = None,
        forecasts: list[dict[str, Any] | int | str] | None = None,
    ) -> None:
        self.runs = runs or {}
        self.forecasts = forecasts or []
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path.endswith("/static/meta.json"):
            run = self.runs[request.url.path.split("/")[2]].pop(0)
            if isinstance(run, int):
                return httpx.Response(run)
            if isinstance(run, str):
                return httpx.Response(200, text=run)
            initialised, available = run
            return httpx.Response(
                200,
                json={
                    "last_run_initialisation_time": initialised,
                    "last_run_availability_time": available,
                    "update_interval_seconds": 3600,
                },
            )
        answer = self.forecasts.pop(0)
        if isinstance(answer, int):
            return httpx.Response(answer)
        if isinstance(answer, str):
            return httpx.Response(200, text=answer)
        return httpx.Response(200, json=answer)

    def forecast_requests(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path == "/v1/forecast"]


class Core:
    """ESPN's core API: each read of a game's play list takes the next of its
    `lists`, plays, a status, a body as given, or a failure to reach it, the
    last answering every read after, and a game with none lists nothing yet.
    Each read of a player's line for a play takes the next of `lines`, by play
    and player, the same way."""

    def __init__(
        self,
        lists: dict[int, list[Any]] | None = None,
        lines: dict[tuple[int, int], list[Any]] | None = None,
    ) -> None:
        self.lists = lists or {}
        self.lines = lines or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        parts = request.url.path.split("/")
        queue: list[Any] = (
            self.lists.setdefault(int(parts[7]), [[]])
            if parts[-1] == "plays"
            else self.lines[(int(parts[11]), int(parts[13]))]
        )
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer)
        if isinstance(answer, str):
            return httpx.Response(200, text=answer)
        if isinstance(answer, list):
            return httpx.Response(200, json=play_fixtures.plays(*answer))
        return httpx.Response(200, json=answer)

    def lists_read(self) -> list[int]:
        return [
            int(request.url.path.split("/")[7])
            for request in self.requests
            if request.url.path.endswith("/plays")
        ]

    def lines_read(self) -> list[tuple[int, int]]:
        return [
            (int(parts[11]), int(parts[13]))
            for parts in (request.url.path.split("/") for request in self.requests)
            if parts[-1] == "0"
        ]


class Site:
    """ESPN's site API: each read of the injury listings takes the next of
    `feeds`, the last answering every read after. With none, it lists one
    healthy player."""

    def __init__(self, *feeds: Any) -> None:
        self.feeds = list(feeds) or [
            listing_fixtures.feed(listing_fixtures.NOTED, season=YEAR)
        ]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        feed = self.feeds.pop(0) if len(self.feeds) > 1 else self.feeds[0]
        return httpx.Response(200, json=feed)


class News:
    """ESPN's NFL news feed and the transactions it files: each read takes the
    next of `feeds` or `filings`, a body or a status, the last answering every
    read after."""

    def __init__(
        self,
        feeds: list[str | int] | None = None,
        filings: list[str | int] | None = None,
    ) -> None:
        self.feeds = feeds or [headline_fixtures.feed()]
        self.filings = filings or [site_fixtures.transactions()]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        queue = self.feeds if request.url.path.endswith("/news") else self.filings
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, int):
            return httpx.Response(answer)
        return httpx.Response(200, text=answer)


def pages(
    nfl: Nfl,
    meteo: Meteo | None = None,
    core: Core | None = None,
    site: Site | None = None,
    news: News | None = None,
) -> Callable[[], PageClient]:
    site = site or Site()
    news = news or News()

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.open-meteo.com":
            return (meteo or Meteo())(request)
        if request.url.host == "sports.core.api.espn.com":
            return (core or Core())(request)
        if request.url.path.endswith(("/nfl/news", "/nfl/transactions")):
            return news(request)
        if request.url.host == "site.api.espn.com":
            return site(request)
        return nfl(request)

    return lambda: PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))


ENDED = object()


class Pushes:
    """ESPN's pushes: each of `batches` is given while the recorder waits for
    its next poll, a document, nothing for a frame that changes none, a failure
    that ends the connection, or `ENDED` where it ends as it should."""

    def __init__(self, *batches: list[Any]) -> None:
        self._batches = list(batches)
        self._given: asyncio.Queue[Any] = asyncio.Queue()

    async def __call__(self, client: PageClient) -> AsyncGenerator[LiveGames | None]:
        while True:
            given = await self._given.get()
            try:
                if isinstance(given, Exception):
                    raise given
                if given is ENDED:
                    return
                if given is None or isinstance(given, LiveGames):
                    yield given
                else:
                    yield parse_live_games(given)
            finally:
                self._given.task_done()

    async def give(self) -> None:
        for one in self._batches.pop(0) if self._batches else ():
            self._given.put_nowait(one)
        await self._given.join()


async def run(
    espn: Espn,
    *,
    polls: int = 1,
    nfl: Nfl | None = None,
    meteo: Meteo | None = None,
    core: Core | None = None,
    site: Site | None = None,
    news: News | None = None,
    pushes: Pushes | None = None,
    between: Callable[[int], None] = lambda poll: None,
    cache: ReadCache | None = None,
) -> list[float]:
    """Serve `polls` polls, calling `between` with each poll's number before
    the next, and returning each wait between them. `cache` is what the
    `league` and `public` clients read through."""
    waited: list[float] = []
    pushes = pushes or Pushes()

    async def sleep(seconds: float) -> None:
        waited.append(seconds)
        await pushes.give()
        between(len(waited))

    await serve(
        anonymous=connect(espn),
        logged_in=connect(espn, read_credentials),
        league=connect(espn, read_credentials, cache),
        public=connect(espn, None, cache),
        pages=pages(nfl or Nfl(), meteo, core, site, news),
        follow=pushes,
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
                        stat(f"01{YEAR}17", {"53": 9.0})
                        | {
                            "seasonId": YEAR,
                            "scoringPeriodId": 17,
                            "statSourceId": 0,
                            "statSplitTypeId": 1,
                        },
                        status="QUESTIONABLE",
                        owned=OWNED,
                    ),
                    player(11, status=None, droppable=False),
                ]
            }
        ],
    )
    await run(espn)

    assert rows("projections", "season, player_id, split, week, stats") == [
        (YEAR, 10, WEEK, 16, None),
        (YEAR, 11, WEEK, 16, None),
        (YEAR, 10, WEEK, 17, '{"23":1.5,"53":4.5,"58":6.0}'),
        (YEAR, 11, WEEK, 17, None),
        (YEAR, 10, WEEK, 18, '{"53":4.0}'),
        (YEAR, 11, WEEK, 18, None),
        (YEAR, 10, SEASON, None, '{"53":70.0}'),
        (YEAR, 11, SEASON, None, None),
        (YEAR, 10, REST_OF_SEASON, None, '{"53":8.5}'),
        (YEAR, 11, REST_OF_SEASON, None, None),
    ]
    assert rows("results", "season, player_id, week, stats") == [
        (YEAR, 10, 17, '{"53":9.0}')
    ]
    assert rows(
        "players",
        "season, player_id, name, pro_team_id, position_id, eligible_slots,"
        " injury_status, last_news_at, droppable",
    ) == [
        (YEAR, 10, "Player 10", 3, 2, "[2,23]", "QUESTIONABLE", 1796477428.0, 1),
        (YEAR, 11, "Player 11", 3, 2, "[2,23]", None, 1796477428.0, 0),
    ]
    assert rows("ownership", "season, player_id, ownership") == [
        (YEAR, 10, '{"percentChange":0.02,"percentOwned":99.6,"percentStarted":97.1}'),
        (YEAR, 11, None),
    ]
    assert rows("pro_teams", "season, pro_team_id, abbrev") == [(YEAR, 6, "Dal")]
    assert attempts(TEMPLATE) == [("read", None, YEAR, '{"scoring_period": 17}', 2, 17)]
    # Every row from one read shares its attempt, which dates them all.
    assert {
        attempt
        for table in (
            "projections",
            "players",
            "ownership",
            "pro_teams",
            "nfl_schedule",
        )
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
                "value": 17,
                "additionalValue": [
                    f"11{YEAR}16",
                    f"11{YEAR}17",
                    f"11{YEAR}18",
                    f"10{YEAR}",
                    f"12{YEAR}",
                ],
            },
            "filterRanksForScoringPeriodIds": {"value": [99]},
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
        (first, 10, WEEK, 17, None),
        (first, 11, WEEK, 17, None),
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
    assert [changed for *_, changed in attempts(TEMPLATE)] == [14, 0, 3]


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


def without_locking(games: dict[str, Any]) -> dict[str, Any]:
    """A schedule whose game is missing a field the schedule's reader needs."""
    for team in games["settings"]["proTeams"]:
        for scheduled in team["proGamesByScoringPeriod"].values():
            for game in scheduled:
                del game["validForLocking"]
    return games


@pytest.mark.parametrize(
    "games",
    [{"settings": {}}, without_locking(schedule((18, 3600.0)))],
    ids=["no clubs", "a game missing a field"],
)
async def test_a_schedule_that_cannot_be_read_costs_the_projections_nothing(
    games: dict[str, Any],
) -> None:
    espn = Espn(
        week=18,
        templates=[{"players": [player(10, stat(f"11{YEAR}18", {"53": 4.0}))]}],
        games=games,
    )
    await run(espn)

    assert [
        (outcome, failure, json.loads(scope).get("failed"))
        for outcome, failure, _, scope, *_ in attempts(TEMPLATE)
    ] == [("failed", "unreadable", {"NFL schedule": "unreadable"})]
    assert (10, WEEK, '{"53":4.0}') in rows("projections", "player_id, split, stats")
    assert rows("pro_teams", "pro_team_id") == []
    assert rows("nfl_schedule", "id") == []


async def test_the_nfl_schedule_is_kept_club_by_club_and_game_by_game() -> None:
    games = schedule((18, 3600.0))
    games["settings"]["proTeams"].append(
        {
            "id": 100,
            "abbrev": "Hom",
            "byeWeek": 9,
            "proGamesByScoringPeriod": games["settings"]["proTeams"][0][
                "proGamesByScoringPeriod"
            ],
        }
    )
    espn = Espn(week=18, templates=[{"players": []}], games=games)
    await run(espn)

    (game,) = games["settings"]["proTeams"][0]["proGamesByScoringPeriod"]["18"]
    kept = {
        (kind, key): json.loads(record)
        for kind, key, record in rows("nfl_schedule", "kind, id, record")
    }
    assert kept == {
        (NFL_CLUB, 6): {"id": 6, "abbrev": "Dal", "byeWeek": 10},
        (NFL_CLUB, 100): {"id": 100, "abbrev": "Hom", "byeWeek": 9},
        (NFL_GAME, game["id"]): game,
    }
    (attempt,) = attempt_ids(TEMPLATE)
    assert kept_schedule(attempt) == parse_nfl_season_schedule(games)


async def test_a_moved_kickoff_is_kept_again_and_a_game_no_longer_listed_as_removed() -> (
    None
):
    games = schedule((17, 3600.0), (18, 7200.0))
    by_week = games["settings"]["proTeams"][0]["proGamesByScoringPeriod"]
    (moved,), (dropped,) = by_week["17"], by_week["18"]
    espn = Espn(week=17, templates=[{"players": []}] * 3, games=games)
    before = copy.deepcopy(games)

    def between(poll: int) -> None:
        if poll == 1:
            moved["date"] += 86_400_000
            del by_week["18"]

    await run(espn, polls=2, between=between)

    first, second = attempt_ids(TEMPLATE)
    assert rows("nfl_schedule", "attempt_id, kind, id, record IS NULL") == [
        (first, NFL_CLUB, 6, 0),
        (first, NFL_GAME, moved["id"], 0),
        (first, NFL_GAME, dropped["id"], 0),
        (second, NFL_GAME, moved["id"], 0),
        (second, NFL_GAME, dropped["id"], 1),
    ]
    assert kept_schedule(first) == parse_nfl_season_schedule(before)
    assert kept_schedule(second) == parse_nfl_season_schedule(games)
    assert kept_schedule(first - 1) is None


def kept_schedule(at: int) -> NflSeasonSchedule | None:
    with closing(open_history(readonly=True)) as history:
        return nfl_schedule_at(history, season=YEAR, at=at)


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
            anonymous=connect(espn),
            public=connect(espn),
            pages=pages(Nfl()),
            follow=Pushes(),
            sleep=sleep,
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

    first, _ = espn.simulation_reads()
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
    assert attempts(LEAGUE_SOURCE) == []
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

    assert espn.simulation_reads() == []
    assert len(espn.to(TEMPLATE_PATH)) == 1


LAMB_KEPT = (
    '{"ceedee-lamb":["CeeDee Lamb","WR","Ankle",'
    '"Limited Participation in Practice","Questionable"]}'
)
DAY = 86400


def cowboys_filed(week: int) -> str:
    """A week's page on which Dallas has filed and Philadelphia has not."""
    return fixtures.page(
        fixtures.DALLAS_PHILADELPHIA
        + fixtures.club("Cowboys", fixtures.LAMB)
        + fixtures.awaited("Eagles"),
        week=week,
    )


async def test_each_club_s_filing_is_kept_for_every_week_with_a_kickoff_ahead() -> None:
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        # Week 13's last game has kicked off and week 15's first is past the
        # week ahead, so neither page is read.
        games=schedule((13, -DAY), (14, 2 * DAY), (15, 9 * DAY)),
    )
    nfl = Nfl({14: [cowboys_filed(14)]})
    await run(espn, nfl=nfl)

    assert nfl.weeks() == [f"/injuries/league/{YEAR}/REG14"]
    # A club yet to file is kept as nothing, so even a later filing of nobody
    # differs from it.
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
    brown = fixtures.row(
        player="A.J. Brown",
        slug="aj-brown",
        position="WR",
        injury="Hamstring",
        practice="",
        game="Out",
    )
    both_filed = fixtures.page(
        fixtures.DALLAS_PHILADELPHIA
        + fixtures.club("Cowboys", fixtures.LAMB)
        + fixtures.club("Eagles", brown),
        week=14,
    )
    nfl = Nfl({14: [cowboys_filed(14), both_filed]})
    await run(espn, polls=2, nfl=nfl)
    first_read, second_read = attempt_ids(INJURY_REPORT)

    # Week 15's address redirects to another week's until NFL.com reaches it,
    # and the page it leads to is not downloaded.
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
    nfl = Nfl({18: [cowboys_filed(18)]})
    await run(espn, nfl=nfl)

    assert nfl.requests == []
    assert attempts(INJURY_REPORT) == [("not_due", None, None, None, None, 0)]


async def test_a_page_that_fails_or_is_not_the_report_fails_the_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    espn = Espn(
        week=14,
        templates=[{"players": []}, {"players": []}],
        games=schedule((14, DAY)),
    )
    nfl = Nfl({14: [503, fixtures.NOT_THE_REPORT]})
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


SITEMAP = "/sitemap-fast-changing.xml"
INACTIVE_ARTICLE = "/news/week-14-inactives-players-ruled-out"


def week_14_article(
    titans: tuple[str, ...] = ("S Amani Hooker", "LB Arden Key"),
    jaguars: tuple[str, ...] = ("CB Keith Taylor",),
) -> str:
    return inactive_fixtures.STRIP + inactive_fixtures.game(
        ("TEN", "titans"),
        ("JAX", "jaguars"),
        YEAR,
        14,
        inactive_fixtures.club("titans", *titans),
        inactive_fixtures.club("jaguars", *jaguars),
    )


def inactives_published(*articles: str) -> dict[str, str]:
    """The sitemap naming each inactive article, the first the newest, and the
    articles: one wave's where none is given."""
    articles = articles or (week_14_article(),)
    index = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(
            f"<url><loc>https://www.nfl.com{INACTIVE_ARTICLE}-{number}</loc>"
            f"<lastmod>2026-12-13T16:{30 - number}:00Z</lastmod></url>"
            for number in range(len(articles))
        )
        + "</urlset>"
    )
    return {SITEMAP: index} | {
        f"{INACTIVE_ARTICLE}-{number}": article
        for number, article in enumerate(articles)
    }


async def test_each_club_s_inactive_list_is_kept_for_a_game_about_to_kick_off() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, 3600)))
    await run(espn, nfl=Nfl(articles=inactives_published()))

    assert rows("inactives", "season, week, club, listing") == [
        (YEAR, 14, "TEN", '[["Amani Hooker","S"],["Arden Key","LB"]]'),
        (YEAR, 14, "JAX", '[["Keith Taylor","CB"]]'),
    ]
    assert attempts(INACTIVES) == [("read", None, YEAR, '{"weeks": [14]}', 3, 2)]


async def test_a_club_whose_list_reads_empty_is_not_kept() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, 3600)))
    article = week_14_article(jaguars=())
    await run(espn, nfl=Nfl(articles=inactives_published(article)))

    assert rows("inactives", "club") == [("TEN",)]


async def test_a_game_two_articles_carry_keeps_the_newer_list() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, 3600)))
    newer = week_14_article(jaguars=("CB Keith Taylor", "WR Ray Other"))
    await run(espn, nfl=Nfl(articles=inactives_published(newer, week_14_article())))

    assert rows("inactives", "club, listing")[1:] == [
        ("JAX", '[["Keith Taylor","CB"],["Ray Other","WR"]]')
    ]


async def test_an_article_with_no_game_fails_the_read_and_the_rest_is_kept() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, 3600)))
    articles = inactives_published(inactive_fixtures.STRIP, week_14_article())
    await run(espn, nfl=Nfl(articles=articles))

    assert [(outcome, failure) for outcome, failure, *_ in attempts(INACTIVES)] == [
        ("failed", "unreadable")
    ]
    assert rows("inactives", "club") == [("TEN",), ("JAX",)]


def listings_kept() -> list[tuple[int, dict[str, Any] | None]]:
    return [
        (player_id, None if listing is None else json.loads(listing))
        for player_id, listing in rows("injury_listings", "player_id, listing")
    ]


async def test_each_player_espn_lists_is_kept_as_it_changes_and_as_dropped() -> None:
    espn = Espn(week=14, templates=[{"players": []}] * 4, games=schedule((14, DAY)))
    hurt, noted = listing_fixtures.HAMSTRING, listing_fixtures.NOTED
    ruled_out = hurt | {"status": "Out"}
    site = Site(
        listing_fixtures.feed(hurt, noted, season=YEAR),
        listing_fixtures.feed(ruled_out, season=YEAR),
    )
    await run(espn, polls=4, site=site)

    # The listings are read every third poll: the first and the fourth here.
    assert len(site.requests) == 2
    kept = listings_kept()
    assert [(player, listing and listing["status"]) for player, listing in kept] == [
        (4040715, "Questionable"),
        (3915511, "Active"),
        (4040715, "Out"),
        (3915511, None),
    ]
    assert kept[0][1] == {
        "entry_id": "4640715",
        "name": "Hurt Receiver",
        "club": "CIN",
        "position": "WR",
        "status": "Questionable",
        "fantasy_status": "QUESTIONABLE",
        "updated_at": "2026-12-17T21:13:00+00:00",
        "injury": "Hamstring",
        "location": "Leg",
        "detail": "Strain",
        "side": None,
        "return_date": "2026-12-20",
        "note": "Receiver (hamstring) was limited in Thursday's practice.",
        "long_note": (
            "Receiver (hamstring) was limited in Thursday's practice. More on that."
        ),
    }
    assert [outcome for outcome, *_ in attempts(INJURY_LISTINGS)] == ["read", "read"]


async def test_a_feed_read_in_part_keeps_what_it_read_and_drops_nobody() -> None:
    espn = Espn(week=14, templates=[{"players": []}] * 4, games=schedule((14, DAY)))
    hurt, noted = listing_fixtures.HAMSTRING, listing_fixtures.NOTED
    in_part = listing_fixtures.feed(hurt | {"status": "Out"}, season=YEAR)
    in_part["injuries"].append({"displayName": "A Club Left Unread"})
    await run(
        espn,
        polls=4,
        site=Site(listing_fixtures.feed(hurt, noted, season=YEAR), in_part),
    )

    assert [
        (player, listing and listing["status"]) for player, listing in listings_kept()
    ] == [(4040715, "Questionable"), (3915511, "Active"), (4040715, "Out")]
    assert [
        (outcome, json.loads(scope))
        for outcome, _, _, scope, *_ in attempts(INJURY_LISTINGS)
    ] == [("read", {"passed_over": 0}), ("read", {"passed_over": 1})]


async def test_listings_for_another_season_are_not_kept() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, DAY)))
    stale = listing_fixtures.feed(listing_fixtures.HAMSTRING, season=YEAR - 1)
    await run(espn, site=Site(stale))

    assert [
        (outcome, failure) for outcome, failure, *_ in attempts(INJURY_LISTINGS)
    ] == [("failed", "unreadable")]
    assert rows("injury_listings", "player_id") == []


async def test_with_no_kickoff_within_a_week_the_listings_are_not_due() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, 8 * DAY)))
    site = Site()
    await run(espn, site=site)

    assert site.requests == []
    assert [outcome for outcome, *_ in attempts(INJURY_LISTINGS)] == ["not_due"]


async def test_an_answer_that_is_not_the_listings_fails_the_read() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, DAY)))
    await run(espn, site=Site({"message": "Access Denied"}))

    assert [
        (outcome, failure) for outcome, failure, *_ in attempts(INJURY_LISTINGS)
    ] == [("failed", "unreadable")]
    assert rows("injury_listings", "player_id") == []


def headlines_standing() -> list[list[str]]:
    """The headlines as each read of them left the history, first to last."""
    with closing(open_history(readonly=True)) as history:
        return [
            [
                record["headline"]
                for _, record in history.headlines_at(season=YEAR, at=at)
            ]
            for at in attempt_ids(HEADLINES)
        ]


async def test_a_headline_is_kept_once_and_the_order_whenever_it_changes() -> None:
    espn = Espn(week=14, templates=[{"players": []}] * 10)
    first, second = headline_fixtures.MARIOTA, headline_fixtures.HARMON
    news = News(
        feeds=[
            headline_fixtures.feed(first, second),
            headline_fixtures.feed(second, first),
            headline_fixtures.feed(second),
        ]
    )
    await run(espn, polls=10, news=news)

    one, two = first["headline"], second["headline"]
    # Read every third poll, the last time with nothing new.
    assert headlines_standing() == [[one, two], [two, one], [two], [two]]
    assert [changed for *_, changed in attempts(HEADLINES)] == [3, 1, 1, 0]


async def test_a_feed_that_fails_leaves_the_headlines_as_they_were() -> None:
    espn = Espn(week=14, templates=[{"players": []}] * 4)
    news = News(feeds=[headline_fixtures.feed(headline_fixtures.MARIOTA), 503])
    await run(espn, polls=4, news=news)

    assert headlines_standing() == [[headline_fixtures.MARIOTA["headline"]]] * 2
    assert [(outcome, failure) for outcome, failure, *_ in attempts(HEADLINES)] == [
        ("read", None),
        ("failed", "transport"),
    ]


async def test_a_club_s_entry_is_kept_as_it_grows_and_as_withdrawn() -> None:
    today = datetime.now(UTC).date()
    recent, gone = str(today - timedelta(days=2)), str(today - timedelta(days=9))
    entry = site_fixtures.transaction
    espn = Espn(week=14, templates=[{"players": []}] * 13)
    news = News(
        filings=[
            site_fixtures.transactions(
                entry(recent, 5, "CLE", "Waived WR A Man."),
                entry(recent, 6, "DAL", "Signed K A Man."),
                entry(gone, 6, "DAL", "Released K A Man."),
            ),
            site_fixtures.transactions(
                entry(recent, 5, "CLE", "Waived WR A Man. Signed RB A Man."),
            ),
        ]
    )
    await run(espn, polls=13, news=news)

    # Read every twelfth poll: the first and the last here.
    assert [outcome for outcome, *_ in attempts(NFL_TRANSACTIONS)] == ["read", "read"]
    assert rows("nfl_transactions", "day, pro_team_id, club, description") == [
        (recent, 5, "CLE", "Waived WR A Man."),
        (recent, 6, "DAL", "Signed K A Man."),
        (gone, 6, "DAL", "Released K A Man."),
        (recent, 5, "CLE", "Waived WR A Man. Signed RB A Man."),
        (recent, 6, None, None),
    ]


async def test_with_no_kickoff_within_hours_the_inactives_are_not_due() -> None:
    espn = Espn(week=14, templates=[{"players": []}], games=schedule((14, DAY)))
    nfl = Nfl(articles=inactives_published())
    await run(espn, nfl=nfl)

    assert SITEMAP not in {request.url.path for request in nfl.requests}
    assert attempts(INACTIVES) == [("not_due", None, None, None, None, 0)]


NBM = "ncep_nbm_conus"
ARROWHEAD_STADIUM = 3622
SOLDIER_FIELD = 3933
WEMBLEY_STADIUM = 2455


def forecast(temperature: float) -> dict[str, Any]:
    """A forecast as Open-Meteo answers it, with the time it took to build."""
    return {
        "latitude": 44.5,
        "longitude": -88.06,
        "generationtime_ms": 0.31,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C"},
        "hourly": {"time": ["2026-12-20T18:00"], "temperature_2m": [temperature]},
    }


def kept(temperature: float) -> str:
    """The same forecast as the history keeps it."""
    return json.dumps(
        {
            "hourly": {"temperature_2m": [temperature], "time": ["2026-12-20T18:00"]},
            "hourly_units": {"temperature_2m": "°C", "time": "iso8601"},
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def settled(now: float, hours_ago: float) -> tuple[float, float]:
    """A run that began `hours_ago` and was available an hour later, long
    enough ago to read."""
    return now - hours_ago * 3600, now - hours_ago * 3600 + 3600


def scopes() -> list[dict[str, Any]]:
    return [json.loads(scope) for _, _, _, scope, *_ in attempts(WEATHER)]


async def test_an_open_air_game_s_forecast_is_read_once_a_run() -> None:
    """Read every poll, the forecasts would cost twelve reads for each one
    that could have changed."""
    now = time.time()
    games = schedule((15, 2 * DAY, 501), (15, 2 * DAY, 502), (15, 2 * DAY, 503))
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 3,
        games=games,
        venues={
            501: (LAMBEAU_FIELD, False),
            502: (FORD_FIELD, True),
            503: (SOFI_STADIUM, False),
        },
    )
    earlier, later = settled(now, 3), settled(now, 2)
    meteo = Meteo(
        runs={NBM: [earlier, earlier, later]},
        forecasts=[forecast(1.5), forecast(2.0)],
    )
    await run(espn, polls=3, meteo=meteo)
    first, _, third = attempt_ids(WEATHER)

    # A game under a roof is kept with no forecast, so a game moved under one
    # stops carrying the forecast for its old site.
    assert rows("forecasts", "attempt_id, game_id, venue_id, model, forecast") == [
        (first, 501, LAMBEAU_FIELD, NBM, kept(1.5)),
        (first, 502, FORD_FIELD, None, None),
        (first, 503, SOFI_STADIUM, None, None),
        (third, 501, LAMBEAU_FIELD, NBM, kept(2.0)),
    ]
    first_read, _ = meteo.forecast_requests()
    kickoff = datetime.fromtimestamp(
        games["settings"]["proTeams"][0]["proGamesByScoringPeriod"]["15"][0]["date"]
        / 1000,
        UTC,
    ).replace(minute=0, second=0, microsecond=0)
    assert dict(first_read.url.params) == {
        "latitude": "44.50139",
        "longitude": "-88.06222",
        "models": NBM,
        "hourly": "temperature_2m,precipitation_probability,precipitation,snowfall,"
        "wind_speed_10m,wind_gusts_10m,wind_direction_10m",
        "start_hour": kickoff.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": (kickoff + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
    }
    assert scopes() == [
        {"games": 3, "runs": {NBM: earlier[0]}, "unknown_venues": []},
        {"games": 3, "runs": {NBM: earlier[0]}, "unknown_venues": []},
        {"games": 3, "runs": {NBM: later[0]}, "unknown_venues": []},
    ]


async def test_a_run_is_read_only_once_open_meteo_has_settled_it() -> None:
    """Read at once, a server still serving the run before would have its
    forecast kept as the new run's, and the new one missed for an hour."""
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}],
        games=schedule((15, DAY, 501)),
        venues={501: (LAMBEAU_FIELD, False)},
    )
    meteo = Meteo(runs={NBM: [(now - 3600, now - 120)]})
    await run(espn, meteo=meteo)

    assert meteo.forecast_requests() == []
    [(outcome, _, _, _, entries, changed)] = attempts(WEATHER)
    assert (outcome, entries, changed) == ("read", 0, 0)
    assert scopes()[0]["runs"] == {NBM: now - 3600}


async def test_an_older_run_named_after_a_newer_one_is_not_read_again() -> None:
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 3,
        games=schedule((15, DAY, 501)),
        venues={501: (LAMBEAU_FIELD, False)},
    )
    newer, older = settled(now, 2), settled(now, 3)
    meteo = Meteo(runs={NBM: [newer, older, newer]}, forecasts=[forecast(2.0)])
    await run(espn, polls=3, meteo=meteo)

    assert len(meteo.forecast_requests()) == 1
    assert rows("forecasts", "game_id, forecast") == [(501, kept(2.0))]


async def test_a_forecast_that_cannot_be_read_costs_the_other_games_nothing() -> None:
    """The attempt is kept as failed, but the forecasts read beside the one
    that failed are kept, and are not read again."""
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 2,
        games=schedule((15, DAY, 501), (15, 2 * DAY, 502)),
        venues={501: (LAMBEAU_FIELD, False), 502: (SOLDIER_FIELD, False)},
    )
    run_ = settled(now, 2)
    meteo = Meteo(
        runs={NBM: [run_, run_]},
        forecasts=["<html>Bad gateway</html>", forecast(3.0), forecast(1.5)],
    )
    await run(espn, polls=2, meteo=meteo)
    first, second = attempt_ids(WEATHER)

    assert [(outcome, failure) for outcome, failure, *_ in attempts(WEATHER)] == [
        ("failed", "unreadable"),
        ("read", None),
    ]
    assert scopes()[0]["failed"] == {"game 501": "unreadable"}
    assert rows("forecasts", "attempt_id, game_id, forecast") == [
        (first, 502, kept(3.0)),
        (second, 501, kept(1.5)),
    ]


async def test_a_model_whose_forecasts_fail_is_not_asked_again_that_poll() -> None:
    """Each read of a model that has stopped answering waits out its own
    timeout, and the poll every source shares would wait for all of them."""
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 2,
        games=schedule((15, DAY, 501), (15, 2 * DAY, 502)),
        venues={501: (LAMBEAU_FIELD, False), 502: (SOLDIER_FIELD, False)},
    )
    run_ = settled(now, 2)
    meteo = Meteo(
        runs={NBM: [run_, run_]},
        forecasts=[503, forecast(1.5), forecast(3.0)],
    )
    await run(espn, polls=2, meteo=meteo)
    _, second = attempt_ids(WEATHER)

    assert scopes()[0]["failed"] == {"game 501": "transport"}
    assert len(meteo.forecast_requests()) == 3
    assert rows("forecasts", "attempt_id, game_id") == [(second, 501), (second, 502)]


async def test_a_model_that_fails_costs_the_games_of_another_nothing() -> None:
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}],
        games=schedule((15, DAY, 501), (15, 2 * DAY, 502)),
        venues={501: (WEMBLEY_STADIUM, False), 502: (LAMBEAU_FIELD, False)},
    )
    meteo = Meteo(
        runs={"ecmwf_ifs": [503], NBM: [settled(now, 2)]},
        forecasts=[forecast(1.5)],
    )
    await run(espn, meteo=meteo)

    [(outcome, failure, *_)] = attempts(WEATHER)
    assert (outcome, failure) == ("failed", "transport")
    assert scopes()[0]["failed"] == {"ecmwf_ifs": "transport"}
    assert rows("forecasts", "game_id, model") == [(502, NBM)]


async def test_a_scoreboard_week_that_fails_costs_the_other_week_nothing() -> None:
    now = time.time()
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        games=schedule((14, DAY, 501), (15, 5 * DAY, 502)),
        venues={501: (LAMBEAU_FIELD, False), 502: (SOLDIER_FIELD, False)},
        scoreboards={14: 503},
    )
    meteo = Meteo(runs={NBM: [settled(now, 2)]}, forecasts=[forecast(3.0)])
    await run(espn, meteo=meteo)

    # The week's games are not named one by one, since its scoreboard is.
    assert scopes()[0]["failed"] == {"week 14": "transport"}
    assert rows("forecasts", "game_id") == [(502,)]


async def test_a_forecast_whose_attempt_went_unkept_is_kept_by_the_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Marked as read and dropped, it would not be kept until the model ran
    again, and never after the last run before kickoff."""
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 2,
        games=schedule((15, DAY, 501)),
        venues={501: (LAMBEAU_FIELD, False)},
    )
    run_ = settled(now, 2)
    meteo = Meteo(runs={NBM: [run_, run_]}, forecasts=[forecast(1.5)])
    keep = SqliteHistory.record_attempt
    lost: list[str] = []

    def record_attempt(history: SqliteHistory, **attempt: Any) -> int:
        if attempt["source"] == WEATHER and not lost:
            lost.append(WEATHER)
            raise sqlite3.OperationalError("disk I/O error")
        return keep(history, **attempt)

    monkeypatch.setattr(SqliteHistory, "record_attempt", record_attempt)
    await run(espn, polls=2, meteo=meteo)

    assert len(meteo.forecast_requests()) == 1
    assert rows("forecasts", "game_id, forecast") == [(501, kept(1.5))]


async def test_a_moved_kickoff_or_site_is_read_again_within_one_run() -> None:
    now = time.time()
    espn = Espn(
        week=15,
        templates=[{"players": []}] * 4,
        games=schedule((15, DAY, 501)),
        venues={501: (LAMBEAU_FIELD, False)},
    )
    run_ = settled(now, 2)
    meteo = Meteo(
        runs={NBM: [run_] * 4},
        forecasts=[forecast(1.5), forecast(1.0), forecast(9.0)],
    )

    def move(poll: int) -> None:
        if poll == 1:
            espn.games = schedule((15, DAY + 3 * 3600, 501))
        elif poll == 2:
            espn.venues = {501: (ARROWHEAD_STADIUM, False)}
        elif poll == 3:
            espn.venues = {501: (FORD_FIELD, True)}

    await run(espn, polls=4, meteo=meteo, between=move)

    assert len(meteo.forecast_requests()) == 3
    assert rows("forecasts", "venue_id, model, forecast") == [
        (LAMBEAU_FIELD, NBM, kept(1.5)),
        (LAMBEAU_FIELD, NBM, kept(1.0)),
        (ARROWHEAD_STADIUM, NBM, kept(9.0)),
        (FORD_FIELD, None, None),
    ]


async def test_a_site_missing_from_the_venue_table_is_named_rather_than_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    espn = Espn(
        week=15,
        templates=[{"players": []}],
        games=schedule((15, DAY, 501)),
        venues={501: (99999, False)},
    )
    meteo = Meteo()
    await run(espn, meteo=meteo)

    assert meteo.requests == []
    assert rows("forecasts", "game_id, venue_id, model") == [(501, 99999, None)]
    assert scopes()[0]["unknown_venues"] == [99999]
    assert ("venue without coordinates", None) in warnings(caplog)


async def test_the_sources_share_one_read_of_the_season_and_the_schedule(
    tmp_path: Path,
) -> None:
    """The template, the injury report, the weather, and the plays all ask."""
    espn = Espn(week=14, templates=[{"players": []}])

    await run(
        espn, cache=open_read_cache(tmp_path / "cache.sqlite3", source=CACHE_SOURCE)
    )

    assert (len(espn.to(GAME_PATH)), len(espn.to(SCHEDULE_PATH))) == (1, 1)


async def test_with_no_game_ahead_the_weather_is_not_due() -> None:
    espn = Espn(week=18, templates=[{"players": []}], games=schedule((18, -DAY)))
    meteo = Meteo()
    await run(espn, meteo=meteo)

    assert meteo.requests == []
    assert attempts(WEATHER) == [("not_due", None, None, None, None, 0)]


@pytest.mark.parametrize(
    "venues",
    [
        # A scoreboard that stopped matching the schedule would otherwise read
        # as every game being somewhere else.
        {501: None},
        # And one that stopped naming venues, as every site being unknown.
        {501: (None, None)},
    ],
    ids=["missing", "placeless"],
)
async def test_a_game_ahead_the_scoreboard_cannot_place_fails_the_read(
    venues: Mapping[int, tuple[int | None, bool | None] | None],
) -> None:
    espn = Espn(
        week=15,
        templates=[{"players": []}],
        games=schedule((15, DAY, 501)),
        venues=venues,
    )
    await run(espn)

    assert [(outcome, failure) for outcome, failure, *_ in attempts(WEATHER)] == [
        ("failed", "unreadable")
    ]
    assert rows("forecasts", "game_id") == []


async def test_a_garbled_open_meteo_answer_fails_the_read_as_unreadable() -> None:
    espn = Espn(
        week=15,
        templates=[{"players": []}],
        games=schedule((15, DAY, 501)),
        venues={501: (LAMBEAU_FIELD, False)},
    )
    await run(espn, meteo=Meteo(runs={NBM: ["<html>Moved</html>"]}))

    assert [(outcome, failure) for outcome, failure, *_ in attempts(WEATHER)] == [
        ("failed", "unreadable")
    ]


async def test_a_week_whose_page_fails_costs_the_other_week_nothing() -> None:
    """Failed whole, one week's page could stop every week being recorded for
    as long as it failed."""
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        games=schedule((14, DAY), (15, 5 * DAY)),
    )
    nfl = Nfl({14: [503], 15: [cowboys_filed(15)]})
    await run(espn, nfl=nfl)

    [(outcome, failure, _, scope, *_)] = attempts(INJURY_REPORT)
    assert (outcome, failure) == ("failed", "transport")
    assert json.loads(scope) == {
        "failed": {"week 14": "transport"},
        "weeks": {"15": "published"},
    }
    assert rows("injury_reports", "week, club") == [(15, "DAL"), (15, "PHI")]


HOUR = 3600


async def test_a_game_under_way_keeps_each_play_where_it_changes() -> None:
    espn = Espn(
        week=14, templates=[{"players": []}] * 3, games=schedule((14, -HOUR, 501))
    )
    core = Core(
        {
            501: [
                [play_fixtures.catch(1)],
                # ESPN restamps a play it republishes, which changes nothing.
                [
                    play_fixtures.catch(1, modified="2026-12-14T19:02Z"),
                    play_fixtures.catch(2),
                ],
                [play_fixtures.catch(2, yards=15, modified="2026-12-14T19:07Z")],
            ]
        }
    )
    await run(espn, polls=3, core=core)

    first, second, third = attempt_ids(PLAYS)
    assert rows("plays", "attempt_id, play_id, play ->> '$.statYardage'") == [
        (first, 1, 12),
        (second, 2, 12),
        (third, 2, 15),
        (third, 1, None),
    ]
    assert [
        (outcome, scope, entries, changed)
        for outcome, _, _, scope, entries, changed in attempts(PLAYS)
    ] == [
        ("read", '{"games": [501], "line_reads": 0, "older_copies": []}', 1, 1),
        ("read", '{"games": [501], "line_reads": 0, "older_copies": []}', 2, 1),
        ("read", '{"games": [501], "line_reads": 0, "older_copies": []}', 1, 2),
    ]


async def test_a_closed_game_is_read_again_hourly_until_a_week_after_kickoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [time.time()]
    monkeypatch.setattr(time, "time", lambda: now[0])

    def a_poll_later(poll: int) -> None:
        now[0] += POLL_INTERVAL

    polls = REREAD // POLL_INTERVAL + 1
    espn = Espn(
        week=14,
        templates=[{"players": []}] * polls,
        games=schedule((14, -3 * HOUR, 501), (13, -PLAYS_FOR - HOUR, 502)),
    )
    core = Core({501: [[play_fixtures.catch(1), play_fixtures.end_of_game(2)]]})
    await run(espn, polls=polls, core=core, between=a_poll_later)

    assert core.lists_read() == [501, 501]
    assert [outcome for outcome, *_ in attempts(PLAYS)] == [
        "read",
        *["not_due"] * (polls - 2),
        "read",
    ]


LINES = {
    (1, play_fixtures.COUSINS): [play_fixtures.line(passing={"passingYards": 12.0})],
    (1, play_fixtures.DALLAS): [play_fixtures.line(receiving={"receivingYards": 12.0})],
}
LINES_KEPT = (
    '{"14880":{"passing":{"passingYards":12.0}},'
    '"4240631":{"receiving":{"receivingYards":12.0}}}'
)


async def test_a_player_s_line_is_read_once_for_each_version_of_a_play() -> None:
    espn = Espn(
        week=14, templates=[{"players": []}] * 3, games=schedule((14, -HOUR, 501))
    )
    core = Core(
        {
            501: [
                [play_fixtures.roughed(1)],
                [play_fixtures.roughed(1, modified="2026-12-14T19:02Z")],
                [play_fixtures.roughed(1, yards=22, modified="2026-12-14T19:07Z")],
            ]
        },
        lines=dict(LINES),
    )
    await run(espn, polls=3, core=core)

    cousins, dallas = (1, play_fixtures.COUSINS), (1, play_fixtures.DALLAS)
    assert core.lines_read() == [cousins, dallas, cousins, dallas]
    assert rows("plays", "lines") == [(LINES_KEPT,), (LINES_KEPT,)]


async def test_a_line_is_read_once_its_link_appears() -> None:
    espn = Espn(
        week=14, templates=[{"players": []}] * 2, games=schedule((14, -HOUR, 501))
    )
    core = Core(
        {501: [[play_fixtures.roughed(1, linked=False)], [play_fixtures.roughed(1)]]},
        lines=dict(LINES),
    )
    await run(espn, polls=2, core=core)

    assert core.lines_read() == [(1, play_fixtures.COUSINS), (1, play_fixtures.DALLAS)]
    assert rows("plays", "lines") == [(None,), (LINES_KEPT,)]


async def test_a_line_that_cannot_be_read_leaves_its_play_to_the_next_read() -> None:
    espn = Espn(
        week=14, templates=[{"players": []}] * 2, games=schedule((14, -3 * HOUR, 501))
    )
    core = Core(
        {
            501: [
                [
                    play_fixtures.roughed(1),
                    play_fixtures.catch(2),
                    play_fixtures.end_of_game(3),
                ]
            ]
        },
        lines={
            **LINES,
            (1, play_fixtures.COUSINS): [
                "<html>Service Unavailable</html>",
                play_fixtures.line(passing={"passingYards": 12.0}),
            ],
        },
    )
    await run(espn, polls=2, core=core)

    first, second = attempt_ids(PLAYS)
    # The game is read again at once, though ESPN has closed it.
    assert rows("plays", "attempt_id, play_id") == [(first, 2), (first, 3), (second, 1)]
    assert [
        (outcome, failure, scope) for outcome, failure, _, scope, *_ in attempts(PLAYS)
    ] == [
        (
            "failed",
            "unreadable",
            (
                '{"failed": {"play 1": "unreadable"}, "games": [], "line_reads": 0,'
                ' "older_copies": []}'
            ),
        ),
        ("read", None, '{"games": [501], "line_reads": 2, "older_copies": []}'),
    ]


async def test_a_list_that_fails_costs_the_other_games_nothing() -> None:
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        games=schedule((14, -HOUR, 501), (14, -2 * HOUR, 502), (14, -3 * HOUR, 503)),
    )
    core = Core(
        {
            501: ["<html>Service Unavailable</html>"],
            502: [404],
            503: [[play_fixtures.catch(1)]],
        }
    )
    await run(espn, core=core)

    assert rows("plays", "game_id") == [(503,)]
    assert attempts(PLAYS) == [
        (
            "failed",
            "unreadable",
            YEAR,
            (
                '{"failed": {"game 501": "unreadable", "game 502": "transport"},'
                ' "games": [503], "line_reads": 0, "older_copies": []}'
            ),
            1,
            1,
        )
    ]


async def test_espn_out_of_reach_stops_the_reads_for_that_poll() -> None:
    """Each read would otherwise wait out its own timeout."""
    espn = Espn(
        week=14,
        templates=[{"players": []}],
        games=schedule((14, -HOUR, 501), (14, -2 * HOUR, 502)),
    )
    core = Core(
        {501: [httpx.ConnectTimeout("timed out")], 502: [[play_fixtures.catch(1)]]}
    )
    await run(espn, core=core)

    assert core.lists_read() == [501]


async def test_a_copy_older_than_one_already_read_is_passed_over() -> None:
    """A cache serves copies of different ages, and an older one would read
    as plays taken out."""
    espn = Espn(
        week=14, templates=[{"players": []}] * 3, games=schedule((14, -HOUR, 501))
    )
    newer, older = "2026-12-14T19:02Z", "2026-12-14T18:57Z"
    core = Core(
        {
            501: [
                [
                    play_fixtures.catch(1, modified=older),
                    play_fixtures.catch(2, modified=newer),
                ],
                [play_fixtures.catch(1, modified=older)],
                [
                    play_fixtures.catch(1, modified=older),
                    play_fixtures.catch(2, modified=newer),
                    play_fixtures.catch(3, modified=newer),
                ],
            ]
        }
    )
    await run(espn, polls=3, core=core)

    first, _, third = attempt_ids(PLAYS)
    assert rows("plays", "attempt_id, play_id") == [(first, 1), (first, 2), (third, 3)]
    assert json.loads(attempts(PLAYS)[1][3])["older_copies"] == [501]


GAME = 501


def under_way(polls: int) -> Espn:
    return Espn(
        week=14, templates=[{"players": []}] * polls, games=schedule((14, -HOUR, GAME))
    )


def live(*plays: dict[str, Any], **event: Any) -> dict[str, Any]:
    lines = event.pop("lines", {})
    return live_fixtures.document(live_fixtures.event(GAME, *plays, **event), **lines)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The time, which stands still unless a test moves it."""
    now = [time.time()]
    monkeypatch.setattr(time, "time", lambda: now[0])
    return now


def plays_kept() -> list[tuple[Any, ...]]:
    """Each version of a play: what kept it, its id, its yards, and whether it
    has the penalty flag only the list gives."""
    return rows(
        "plays",
        "(SELECT source FROM attempts WHERE id = attempt_id), play_id % 1000,"
        " play ->> '$.statYardage', play ->> '$.isPenalty'",
    )


async def test_a_pushed_play_is_kept_at_once_and_completed_from_the_list(
    clock: list[float],
) -> None:
    play = live_fixtures.catch(GAME, 330)

    def a_poll_later(poll: int) -> None:
        clock[0] += POLL_INTERVAL

    await run(
        under_way(3),
        polls=3,
        core=Core({GAME: [[], [play]]}),
        pushes=Pushes([live(play)], [live(play, clock="13:30")]),
        between=a_poll_later,
    )

    assert plays_kept() == [(LIVE, 330, 12, None), (PLAYS, 330, 12, 0)]


async def test_a_list_behind_the_push_neither_removes_nor_undoes_a_play(
    clock: list[float],
) -> None:
    known, newest = live_fixtures.catch(GAME, 330), live_fixtures.catch(GAME, 340)
    as_it_was = live_fixtures.catch(GAME, 330, yards=9)
    waits = iter((LIST_BEHIND - 1, POLL_INTERVAL, 0))

    def later(poll: int) -> None:
        clock[0] += next(waits)

    await run(
        under_way(4),
        polls=4,
        core=Core({GAME: [[as_it_was], [as_it_was], [known]]}),
        pushes=Pushes([live(known, newest)]),
        between=later,
    )

    assert plays_kept() == [
        (PLAYS, 330, 9, 0),
        (LIVE, 330, 12, None),
        (LIVE, 340, 12, None),
        (PLAYS, 330, 12, 0),
        # Still missing once the list has had time to show it.
        (PLAYS, 340, None, None),
    ]


async def poll_while_following(
    answer: Callable[[httpx.Request], Coroutine[None, None, httpx.Response]],
    pushes: Pushes,
) -> None:
    espn = under_way(1)
    clients = fantasy_recorder.Clients(
        anonymous=connect(espn)(),
        logged_in=connect(espn)(),
        league=connect(espn)(),
        public=connect(espn)(),
        pages=PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer))),
    )
    with closing(open_history()) as history:
        following = asyncio.create_task(
            fantasy_recorder._follow_live(history, clients, pushes)
        )
        try:
            await fantasy_recorder._attempt(history, PLAYS, clients)
        finally:
            following.cancel()
            await asyncio.wait([following])


async def test_a_play_pushed_while_the_lists_are_read_is_not_removed() -> None:
    first, second = live_fixtures.catch(GAME, 330), live_fixtures.catch(GAME, 340)
    core = Core({GAME: [[first]]})
    pushes = Pushes([live(first, second)])

    async def answer(request: httpx.Request) -> httpx.Response:
        listed = core(request)
        await pushes.give()
        return listed

    await poll_while_following(answer, pushes)

    assert [(source, play) for source, play, *_ in plays_kept()] == [
        (LIVE, 330),
        (LIVE, 340),
    ]


async def test_a_list_report_precedes_a_push_during_line_reads() -> None:
    play = live_fixtures.catch(GAME, 330, penalty=True)
    first = play["text"] + " MIN-D.Dallas was injured during the play."
    second = play["text"] + " MIN-K.Cousins was injured during the play."
    final = play["text"] + " MIN-K.Cousins has returned to the game."
    core = Core({GAME: [[play | {"text": first}]]})
    pushes = Pushes(
        [
            live(play | {"text": second}),
            live(play | {"text": second}, status="post"),
            live(play | {"text": final}, status="post"),
        ]
    )

    async def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/plays"):
            return core(request)
        await pushes.give()
        return httpx.Response(200, json=play_fixtures.line())

    await poll_while_following(answer, pushes)

    assert rows("play_reports", "source, text") == [
        (PLAYS, first),
        ("drive", second),
        ("lastPlay", second),
        ("drive", final),
        ("lastPlay", final),
    ]
    assert plays_kept() == [(LIVE, 330, 12, None)]


async def test_a_closed_list_is_read_again_for_the_plays_a_push_had_first(
    clock: list[float],
) -> None:
    last = live_fixtures.catch(GAME, 330)
    ended = [last, play_fixtures.end_of_game(int(f"{GAME}340"))]

    def a_poll_later(poll: int) -> None:
        clock[0] += 1 if poll == 1 else POLL_INTERVAL

    await run(
        under_way(4),
        polls=4,
        core=(core := Core({GAME: [[], ended]})),
        pushes=Pushes([live(last), live(*ended, status="post", played=100.0)]),
        between=a_poll_later,
    )

    assert len(core.lists_read()) == 3
    assert plays_kept()[-2:] == [(PLAYS, 330, 12, 0), (PLAYS, 340, 0, 0)]


async def test_a_new_connection_does_not_undo_what_the_list_corrected(
    clock: list[float],
) -> None:
    pushed = live(live_fixtures.catch(GAME, 330))

    def a_poll_later(poll: int) -> None:
        clock[0] += POLL_INTERVAL

    await run(
        under_way(4),
        polls=4,
        core=Core({GAME: [[], [live_fixtures.catch(GAME, 330, yards=9)]]}),
        pushes=Pushes([pushed], [ENDED, pushed]),
        between=a_poll_later,
    )

    assert plays_kept() == [(LIVE, 330, 12, None), (PLAYS, 330, 9, 0)]


async def test_a_finished_game_s_plays_are_left_to_its_list() -> None:
    corrected = live_fixtures.catch(GAME, 330, yards=9)
    await run(
        under_way(2),
        polls=2,
        core=Core({GAME: [[corrected]]}),
        pushes=Pushes([live(live_fixtures.catch(GAME, 330), status="post")]),
    )

    assert plays_kept() == [(PLAYS, 330, 9, 0)]


async def test_a_game_s_state_and_its_players_lines_are_kept_where_they_change(
    clock: list[float],
) -> None:
    def line(yards: int) -> dict[str, Any]:
        return live_fixtures.stats(GAME, 14880, {"3": yards})

    await run(
        under_way(2),
        polls=2,
        pushes=Pushes(
            [
                live(lines=line(12)),
                live(lines=line(12)),
                live(lines=line(20)),
                live(clock="13:30", lines=line(20)),
                # ESPN took back what it had credited him with.
                live(clock="13:30"),
            ]
        ),
    )

    assert rows("live_stats", "game_id, player_id, stats") == [
        (GAME, 14880, '{"3":12}'),
        (GAME, 14880, '{"3":20}'),
        (GAME, 14880, None),
    ]
    assert rows("live_games", "state ->> '$.clock'") == [("14:09",), ("13:30",)]
    assert [changed for *_, changed in attempts(LIVE)] == [2, 1, 1, 1]


async def test_an_announcement_and_its_correction_arrive_on_different_copies(
    clock: list[float],
) -> None:
    play = live_fixtures.catch(GAME, 330)
    text = play["text"]
    first = text + " MIN-D.Dallas was injured during the play."
    corrected = text + " MIN-K.Cousins was injured during the play."

    def copies(drive: str, last: str) -> dict[str, Any]:
        event = live_fixtures.event(GAME, play)
        event["lastPlay"] = {**event["lastPlay"], "text": last}
        event["drive"]["plays"][0]["text"] = drive
        return live_fixtures.document(event)

    await run(
        under_way(2),
        polls=2,
        pushes=Pushes(
            [
                copies(text, text),
                copies(first, text),
                copies(first, text),
                copies(first, first),
                copies(first, corrected),
                copies(corrected, corrected),
                live(live_fixtures.catch(GAME, 340)),
            ]
        ),
    )
    before, named, _, fixed, caught_up, later = attempt_ids(LIVE)
    with closing(open_history()) as history:
        changes = history.play_report_changes(season=YEAR, game_id=GAME, until=later)
        assert [(c.source, c.text) for c in changes] == [
            ("drive", first),
            ("lastPlay", first),
            ("lastPlay", corrected),
            ("drive", corrected),
        ]
        for at, count in ((before, 0), (named, 1), (fixed, 3), (caught_up, 4)):
            assert (
                history.play_report_changes(season=YEAR, game_id=GAME, until=at)
                == changes[:count]
            )
        record = history.live_game_at(season=YEAR, game_id=GAME, at=fixed)
        assert list(record.plays) == [int(play["id"])]
        assert record.plays[int(play["id"])]["text"] == corrected


@pytest.mark.parametrize("source", ["recentPlays", "scoringPlays"])
async def test_a_return_can_be_withdrawn_by_the_copy_that_announced_it(
    source: str,
) -> None:
    play = live_fixtures.catch(GAME, 330)
    plain = live_fixtures.event(GAME, play)
    plain[source] = [live_fixtures.pushed(play)]
    given = copy.deepcopy(plain)
    text = play["text"] + " ** Injury Update: MIN-K.Cousins has returned to the game."
    given[source][0]["text"] = text
    await run(under_way(2), polls=2, pushes=Pushes([live_fixtures.document(given)]))
    await run(
        under_way(2),
        polls=2,
        pushes=Pushes([live_fixtures.document(plain)]),
        core=Core({GAME: [[play]]}),
    )

    assert rows("play_reports", "source, text") == [(source, text), (source, None)]
    assert plays_kept() == [(LIVE, 330, 12, None), (PLAYS, 330, 12, 0)]


async def test_a_list_can_report_a_return_before_it_can_replace_a_pushed_play(
    clock: list[float],
) -> None:
    pushed = live_fixtures.catch(GAME, 330)
    listed = live_fixtures.catch(GAME, 330, yards=9)
    text = listed["text"] + " MIN-K.Cousins has returned to the game."
    await run(
        under_way(3),
        polls=3,
        pushes=Pushes([live(pushed)]),
        core=Core({GAME: [[], [listed | {"text": text}], [listed]]}),
    )
    assert rows("play_reports", "source, text") == [(PLAYS, text), (PLAYS, None)]
    assert plays_kept() == [(LIVE, 330, 12, None)]


async def test_reports_are_dated_by_receipt_even_when_their_own_date_stays_put(
    clock: list[float],
) -> None:
    first = {
        "id": "655090",
        "date": "2026-12-25T02:09Z",
        "status": "Questionable",
        "shortComment": "Questionable to return.",
    }
    revised = first | {"shortComment": "He won't return."}

    def report(note: dict[str, str]) -> dict[str, Any]:
        lines = live_fixtures.stats(GAME, 14880, {})
        lines["14880"]["injury"] = note
        return live(lines=lines)

    def later(_: int) -> None:
        clock[0] += 10

    clear = live(lines=live_fixtures.stats(GAME, 14880, {}))
    await run(
        under_way(3),
        polls=3,
        pushes=Pushes(
            [clear, report(first), report(first), None],
            [ENDED, report(revised), clear],
        ),
        between=later,
    )
    before, added, changed, withdrawn = attempt_ids(LIVE)
    with closing(open_history()) as history:

        def reports(at: int) -> Mapping[int, Mapping[str, Any]]:
            return history.live_game_at(season=YEAR, game_id=GAME, at=at).injuries

        assert reports(before) == reports(withdrawn) == {}
        assert reports(added) == {14880: first}
        assert reports(changed) == {14880: revised}
        changes = history.live_injury_changes(
            season=YEAR, game_id=GAME, until=withdrawn
        )
        assert (
            history.live_injury_changes(season=YEAR, game_id=GAME, until=added)
            == changes[:1]
        )
        assert [(c.player_id, c.attempt_id, c.report) for c in changes] == [
            (14880, added, first),
            (14880, changed, revised),
            (14880, withdrawn, None),
        ]
        assert changes[1].finished_at - changes[0].finished_at == 10
    assert rows("live_stats", "player_id, stats") == [(14880, "{}")]


async def test_an_older_checkpoint_after_a_restart_does_not_withdraw_a_report(
    clock: list[float],
) -> None:
    lines = live_fixtures.stats(GAME, 10, {})
    clear = parse_live_games(live(lines=lines), message=10)
    lines["10"]["injury"] = {"status": "Questionable"}
    added = parse_live_games(live(lines=lines), message=11)
    lines["10"]["injury"]["status"] = "Out"
    revised = parse_live_games(live(lines=lines), message=12)

    def later(_: int) -> None:
        clock[0] += HEARD_EVERY

    await run(
        under_way(3),
        polls=3,
        pushes=Pushes([clear, added], [None]),
        between=later,
    )
    await run(
        under_way(2),
        polls=2,
        pushes=Pushes([clear, added, revised]),
    )
    assert rows("live_injuries", "report ->> 'status'") == [("Questionable",), ("Out",)]


async def test_a_restart_can_reveal_a_withdrawal_only_for_games_still_listed() -> None:
    other = GAME + 1
    lines = live_fixtures.stats(GAME, 10, {}) | live_fixtures.stats(other, 11, {})
    for line in lines.values():
        line["injury"] = {"status": "Questionable"}
    both = live_fixtures.document(
        live_fixtures.event(GAME), live_fixtures.event(other), **lines
    )
    await run(under_way(2), polls=2, pushes=Pushes([both]))
    await run(under_way(2), polls=2, pushes=Pushes([live()]))

    at = attempt_ids(LIVE)[-1]
    with closing(open_history()) as history:
        assert history.live_game_at(season=YEAR, game_id=GAME, at=at).injuries == {}
        assert history.live_game_at(season=YEAR, game_id=other, at=at).injuries == {
            11: {"status": "Questionable"}
        }


async def test_a_quiet_connection_is_told_from_a_lost_one(
    clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fantasy_recorder, "LONGEST_PAUSE", 0.0)

    def later(poll: int) -> None:
        clock[0] += HEARD_EVERY

    lost = SourceUnreachableError("follow_games", "ConnectionClosedError")
    await run(
        under_way(5),
        polls=5,
        pushes=Pushes([live(), None], [None, None], [lost], [live()]),
        between=later,
    )

    assert [
        (outcome, failure, changed) for outcome, failure, *_, changed in attempts(LIVE)
    ] == [
        ("read", None, 1),
        ("read", None, 0),
        ("failed", "transport", 0),
        ("read", None, 0),
    ]


async def test_only_connections_that_fail_in_turn_wait_longer_each_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    enough = asyncio.Event()

    async def keep(*_: Any) -> None:
        if len(waits) >= 5:
            enough.set()
            await asyncio.Event().wait()
        if len(waits) in (2, 3):
            raise SourceUnreachableError("follow_games", "ConnectionClosedError")

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(fantasy_recorder, "_keep_live", keep)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    with closing(open_history()) as history:
        clients: Any = None
        following = asyncio.create_task(
            fantasy_recorder._follow_live(history, clients, Pushes())
        )
        await enough.wait()
        following.cancel()
        await asyncio.wait([following])

    assert waits == [1.0, 1.0, 1.0, 2.0, 1.0]
    assert [outcome for outcome, *_ in attempts(LIVE)] == ["failed"] * 2


def league_kept(kind: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(history_path())) as connection:
        return connection.execute(
            "SELECT attempt_id, id, record FROM league_state WHERE kind = ?"
            " ORDER BY rowid",
            (kind,),
        ).fetchall()


SMALL = "mSettings+mTeam+mStandings+mTransactions2+mPendingTransactions"


def bound(league: League, polls: int) -> Espn:
    bind()
    return Espn(
        week=14,
        templates=[{"players": []}] * polls,
        simulations=[{}],
        league=league,
    )


POLL = [
    "kona_league_communication",
    SMALL,
    "mTransactions2",
    "mMatchup",
    "kona_player_info",
    "mMatchupScore",
]
"""What one poll reads of the bound league: the activity feed, the four views,
the closed period's moves, every roster, the waivers, and the matchups."""


async def test_a_league_read_espn_confirms_unchanged_keeps_what_it_held(
    tmp_path: Path,
) -> None:
    league = League()
    espn = bound(league, polls=2)

    await run(
        espn,
        polls=2,
        cache=open_read_cache(tmp_path / "cache.sqlite3", source=CACHE_SOURCE),
    )

    assert league.confirmed == POLL
    attempts = [
        (outcome, changed)
        for source, outcome, changed in rows("attempts", "source, outcome, changed")
        if source in (LEAGUE_SOURCE, MATCHUPS, ACTIVITY)
    ]
    assert attempts[3:] == [("read", 0), ("read", 0), ("read", 0)]


async def test_a_bound_league_is_read_whole_every_poll_and_kept_where_it_changed() -> (
    None
):
    league = League()
    espn = bound(league, polls=3)
    await run(espn, polls=3)

    first, *_ = attempt_ids(LEAGUE_SOURCE)
    assert league.asked == POLL * 3
    assert [
        (attempt, kind, key)
        for attempt, kind, key in rows("league_state", "attempt_id, kind, id")
        if kind not in ("matchup", "activity")
    ] == [
        (first, "settings", 0),
        (first, "status", 0),
        (first, "team", 1),
        (first, "team", 2),
        (first, "managers", 1),
        (first, "managers", 2),
        (first, "roster", 1),
        (first, "roster", 2),
        (first, "locks", 1),
        (first, "locks", 2),
        (first, "waiver", 301),
    ]
    teams = [json.loads(record) for _, _, record in league_kept("team")]
    # Nothing of the owner's own plans, and no logo.
    assert {key for record in teams for key in record} == {
        "id",
        "name",
        "waiverRank",
        "record",
        "owners",
        "primaryOwner",
    }
    assert [json.loads(record) for _, _, record in league_kept("managers")] == [
        ["Pat"],
        ["Pat"],
    ]
    assert next(json.loads(record) for _, _, record in league_kept("roster")) == [
        {
            "acquisitionType": "DRAFT",
            "lineupSlotId": 20,
            "playerId": 101,
            "status": "NORMAL",
        },
        {
            "acquisitionType": "DRAFT",
            "lineupSlotId": 2,
            "playerId": 102,
            "status": "NORMAL",
        },
    ]
    assert [json.loads(record) for _, _, record in league_kept("waiver")] == [
        {"status": "WAIVERS", "waiverProcessDate": CLEARS}
    ]
    assert [json.loads(record) for _, _, record in league_kept("matchup")] == [
        {
            "id": 1,
            "matchupPeriodId": 14,
            "home": {"teamId": 1, "totalPoints": 0.0},
            "away": {"teamId": 2, "totalPoints": 0.0},
            "winner": "UNDECIDED",
        }
    ]
    assert [
        (outcome, changed) for outcome, _, _, _, _, changed in attempts(LEAGUE_SOURCE)
    ] == [("read", 11), ("read", 0), ("read", 0)]


async def test_the_feed_is_kept_a_topic_at_a_time_as_espn_gives_it() -> None:
    league = League()

    def another(poll: int) -> None:
        league.feed.insert(0, settings_topic("topic-2", CLEARS + 1))

    espn = bound(league, polls=2)
    await run(espn, polls=2, between=another)

    first, second = attempt_ids(ACTIVITY)
    kept = league_kept("activity")
    assert [(attempt, key) for attempt, key, _ in kept] == [
        (first, "topic-1"),
        (second, "topic-2"),
    ]
    assert [json.loads(record) for _, _, record in kept] == league.feed[::-1]


async def test_a_lineup_change_is_kept_with_the_roster_it_changed() -> None:
    league = League()

    def lineup_change(poll: int) -> None:
        if poll == 2:
            league.transactions[14] = [move("a1", 1)]
            league.rosters[1] = [entry(101, 2), entry(102, 20)]

    espn = bound(league, polls=3)
    await run(espn, polls=3, between=lineup_change)

    *_, third = attempt_ids(LEAGUE_SOURCE)
    assert [
        (attempt, kind, key)
        for attempt, kind, key in rows("league_state", "attempt_id, kind, id")
        if attempt >= third
    ] == [(third, "transaction", "a1"), (third, "roster", 1)]
    (filed,) = [json.loads(record) for _, _, record in league_kept("transaction")]
    assert filed["memberId"] == SWID


async def test_a_drop_is_kept_with_the_roster_and_the_waivers_it_changed() -> None:
    league = League()

    def drop(poll: int) -> None:
        if poll == 2:
            league.transactions[14] = [move("d1", 1, item="DROP", to_team=0)]
            league.rosters[1] = [entry(101, 20)]
            league.waivers = [301, 102]

    espn = bound(league, polls=3)
    await run(espn, polls=3, between=drop)

    *_, third = attempt_ids(LEAGUE_SOURCE)
    assert [
        (attempt, kind, key)
        for attempt, kind, key in rows("league_state", "attempt_id, kind, id")
        if attempt >= third
    ] == [
        (third, "transaction", "d1"),
        (third, "roster", 1),
        (third, "waiver", 102),
    ]


async def test_a_move_filed_for_the_coming_period_is_kept() -> None:
    league = League()
    league.transaction_period = 15
    league.transactions[15] = [move("n1", 2, kind="FREEAGENT", item="ADD")]
    espn = bound(league, polls=1)
    await run(espn)

    assert league.asked[1:4] == [SMALL, "mTransactions2", "mTransactions2"]
    assert [key for _, key, _ in league_kept("transaction")] == ["n1"]


async def test_an_item_no_longer_pending_is_kept_as_removed() -> None:
    league = League()
    league.pending = [
        move("p1", 2, kind="TRADE_PROPOSAL", item="TRADE", status="PENDING")
    ]

    def resolved(poll: int) -> None:
        league.pending = []

    espn = bound(league, polls=2)
    await run(espn, polls=2, between=resolved)

    first, second = attempt_ids(LEAGUE_SOURCE)
    assert [
        (attempt, key, record is None)
        for attempt, key, record in league_kept("pending")
    ] == [(first, "p1", False), (second, "p1", True)]


async def test_a_waiver_read_that_fails_removes_nobody_from_waivers() -> None:
    league = League()

    def failing(poll: int) -> None:
        league.failing = {"kona_player_info": 503} if poll == 1 else {}

    espn = bound(league, polls=3)
    await run(espn, polls=3, between=failing)

    first, *_ = attempt_ids(LEAGUE_SOURCE)
    assert [
        (outcome, json.loads(scope).get("failed"))
        for outcome, _, _, scope, _, _ in attempts(LEAGUE_SOURCE)
    ] == [("read", None), ("failed", {"waivers": "transport"}), ("read", None)]
    assert [
        (attempt, key, record is None) for attempt, key, record in league_kept("waiver")
    ] == [(first, 301, False)]


async def test_a_league_read_espn_refuses_the_login_for_is_kept_as_refused() -> None:
    league = League()
    league.failing = {SMALL: 401}

    def answering(poll: int) -> None:
        league.failing = {SMALL: 503}

    espn = bound(league, polls=2)
    await run(espn, polls=2, between=answering)

    assert [(outcome, failure) for outcome, failure, *_ in attempts(LEAGUE_SOURCE)] == [
        ("failed", "refused"),
        ("failed", "transport"),
    ]


async def test_a_roster_read_that_fails_costs_the_rest_nothing() -> None:
    """The next poll reads the rosters again with everything else."""
    league = League()
    league.failing = {"mMatchup": 503}

    def answering(poll: int) -> None:
        league.failing = {}

    espn = bound(league, polls=2)
    await run(espn, polls=2, between=answering)

    assert league.asked == POLL * 2
    first, second = attempt_ids(LEAGUE_SOURCE)
    assert [
        (outcome, failure, json.loads(scope).get("failed"))
        for outcome, failure, _, scope, _, _ in attempts(LEAGUE_SOURCE)
    ] == [("failed", "transport", {"rosters": "transport"}), ("read", None, None)]
    assert [(attempt, key) for attempt, key, _ in league_kept("roster")] == [
        (second, 1),
        (second, 2),
    ]
    assert [(attempt, key) for attempt, key, _ in league_kept("waiver")] == [
        (first, 301)
    ]
