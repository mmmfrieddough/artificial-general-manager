"""The installation's recorder.

Each source reads on its own and as often as it needs, and every attempt is
kept in the installation's history whatever came of it.
"""

import asyncio
import contextlib
import json
import logging
import math
import signal
import sqlite3
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any

from espn_fantasy import (
    ProjectionLine,
    SimulationRun,
    read_nfl_season_schedule,
    read_season_simulation,
    read_season_state,
    read_template_projections,
)
from espn_fantasy.game_summaries import read_scoreboard
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnTransportError,
    EspnUnreadableError,
)
from fantasy_data import (
    COVERED,
    SETTLED,
    VENUES,
    ModelRun,
    PageClient,
    ReportState,
    SourceError,
    SourceUnreadableError,
    open_client,
    read_forecast,
    read_run,
    read_weekly_filings,
)
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    INJURY_REPORT,
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    TEMPLATE,
    WEATHER,
    WEEK,
    Fact,
    NotConfigured,
    Run,
    Split,
    SqliteHistory,
    UnknownSchema,
    open_history,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

SERVICE = "fantasy-recorder"

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Reading:
    season: int
    scope: Mapping[str, Any]
    entries: int
    facts: tuple[Fact, ...]
    on_kept: Callable[[], None] | None = None
    """What the source learns from the read once it is kept, and not before,
    since a read whose attempt went unkept taught the history nothing."""


class NotDue(Exception):
    """The source has nothing to read now, such as the injury report out of
    season."""


class Unreadable(Exception):
    """An answer that did not carry what the source reads, which is what a
    changed answer would look like."""


@dataclass(frozen=True, slots=True)
class ForecastRead:
    initialised_at: float
    """When the run the forecast came from began."""

    kickoff: datetime
    venue_id: int


@dataclass(frozen=True, slots=True)
class Clients:
    anonymous: EspnHttpClient
    logged_in: EspnHttpClient
    pages: PageClient
    forecasts_read: dict[int, ForecastRead] = field(default_factory=dict)
    """Each game's latest forecast kept, so that a forecast is read once a run."""


def _anonymous() -> EspnHttpClient:
    # Not through the installation's cache, whose record beneath it would keep
    # a copy of each template read, megabytes every poll.
    return EspnHttpClient(credentials=None)


def _logged_in() -> EspnHttpClient:
    # Not through the cache either, since a simulation read is megabytes too.
    return EspnHttpClient(credentials=read_credentials)


def _pages() -> PageClient:
    # Not through the shared page cache either: every read here asks afresh.
    # A redirect says on its own that NFL.com has not reached a week, so the
    # page it leads to, read at its own address, is not downloaded again.
    return open_client(follow_redirects=False)


async def serve(
    *,
    anonymous: Callable[[], EspnHttpClient] = _anonymous,
    logged_in: Callable[[], EspnHttpClient] = _logged_in,
    pages: Callable[[], PageClient] = _pages,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    clients = Clients(anonymous(), logged_in(), pages())
    history: SqliteHistory | None = None
    # Polls since each source's last attempt, taken from the history once it
    # opens so that a restart keeps each source's pace.
    since_attempt = dict.fromkeys(SOURCES, math.inf)
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a file this build
                # cannot open would otherwise take the process with it.
                if history is None:
                    history = open_history()
                    since_attempt |= {
                        state.source: (time.time() - state.latest) // POLL_INTERVAL
                        for state in history.sources()
                        if state.source in SOURCES
                    }
            except (UnknownSchema, OSError, sqlite3.Error) as failure:
                _logger.warning("history unopened", extra={"detail": repr(failure)})
            else:
                for name, source in SOURCES.items():
                    if since_attempt[name] * POLL_INTERVAL < source.every:
                        continue
                    if await _attempt(history, name, partial(source.read, clients)):
                        since_attempt[name] = 0
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            for name in since_attempt:
                since_attempt[name] += 1
            await sleep(POLL_INTERVAL)
    finally:
        await clients.anonymous.aclose()
        await clients.logged_in.aclose()
        await clients.pages.aclose()
        if history is not None:
            history.close()


async def _attempt(
    history: SqliteHistory, source: str, read: Callable[[], Awaitable[Reading]]
) -> bool:
    """Read one source and keep the attempt, whatever came of it, returning
    whether it made one: a source with no league or login to read with makes
    none."""
    started_at = time.time()
    reading: Reading | None = None
    outcome: dict[str, Any]
    try:
        reading = await read()
    except NotConfigured:
        return False
    except NotDue:
        outcome = {"outcome": "not_due"}
    except Exception as failure:
        # Whatever it is, so that a failed read never stops the polling.
        kind = _failure(failure)
        _logger.warning(
            "read failed",
            exc_info=kind == "error",
            extra={"source": source, "detail": repr(failure)},
        )
        outcome = {"outcome": "failed", "failure": kind}
    else:
        outcome = {
            "outcome": "read",
            "season": reading.season,
            "scope": reading.scope,
            "entries": reading.entries,
            "facts": reading.facts,
        }
    changed = None
    try:
        changed = history.record_attempt(
            source=source, started_at=started_at, finished_at=time.time(), **outcome
        )
    except sqlite3.Error as failure:
        _logger.warning(
            "attempt unkept", extra={"source": source, "detail": repr(failure)}
        )
    else:
        if reading is not None and reading.on_kept is not None:
            reading.on_kept()
    if reading is not None:
        _logger.info(
            "read",
            extra={
                "source": source,
                "season": reading.season,
                "entries": reading.entries,
                "changed": changed,
            },
        )
    return True


def _failure(failure: Exception) -> str:
    if isinstance(failure, EspnUnreadableError | SourceUnreadableError | Unreadable):
        return "unreadable"
    if isinstance(failure, EspnTransportError | SourceError):
        return "transport"
    return "error"


async def _read_template(clients: Clients) -> Reading:
    reads = clients.anonymous
    state = await read_season_state(reads)
    season = state.season
    template = await read_template_projections(
        reads, season=season, first_week=state.scoring_period
    )
    splits: dict[tuple[Split, int | None], Mapping[int, ProjectionLine]] = {
        **{(WEEK, week): lines for week, lines in template.weeks.items()},
        (SEASON, None): template.season,
        (REST_OF_SEASON, None): template.rest_of_season,
    }
    return Reading(
        season=season,
        scope={"first_week": state.scoring_period},
        entries=len(template.players),
        facts=(
            *(
                Fact(
                    "projections",
                    (season, player_id, split, week),
                    (_spelled(stats),),
                )
                for (split, week), lines in splits.items()
                for player_id, stats in lines.items()
            ),
            *(
                Fact(
                    "players",
                    (season, player_id),
                    (
                        player.name,
                        player.pro_team_id,
                        player.position_id,
                        _spelled(player.eligible_slots),
                        player.injury_status,
                        player.last_news_at,
                    ),
                )
                for player_id, player in template.players.items()
            ),
            *(
                Fact("ownership", (season, player_id), (_spelled(player.ownership),))
                for player_id, player in template.players.items()
            ),
        ),
    )


async def _read_simulation(clients: Clients) -> Reading:
    installation = read_installation()
    season, league_id = installation.season, installation.league_id
    simulation = await read_season_simulation(
        clients.logged_in, season=season, league_id=league_id
    )
    runs: dict[Run, SimulationRun] = {
        run: simulated
        for run, simulated in (
            (CURRENT, simulation.current),
            (DRAFT_DAY, simulation.draft_day),
        )
        if simulated is not None
    }
    facts = tuple(
        Fact(
            "simulations",
            (season, league_id, team_id, run),
            (simulated.run_at, _spelled(results)),
        )
        for run, simulated in runs.items()
        for team_id, results in simulated.teams.items()
    )
    return Reading(
        season=season,
        scope={"league_id": league_id, "runs": list(runs)},
        entries=len(facts),
        facts=facts,
    )


REPORT_AHEAD = 7 * 86400
"""Seconds before a kickoff its week's injury report is read from: past any
club's first filing for the game."""


async def _read_injury_report(clients: Clients) -> Reading:
    """Each club's filing for every week with a game still to kick off within
    `REPORT_AHEAD`. A week NFL.com has not reached yet keeps nothing."""
    state = await read_season_state(clients.anonymous)
    season = state.season
    schedule = await read_nfl_season_schedule(clients.anonymous, season=season)
    now = time.time()
    weeks = sorted(
        {
            game.scoring_period
            for game in schedule.games.values()
            if game.kickoff is not None
            and 0 < game.kickoff.timestamp() - now <= REPORT_AHEAD
        }
    )
    if not weeks:
        raise NotDue
    pages: dict[int, str] = {}
    facts: list[Fact] = []
    entries = 0
    for week in weeks:
        filings = await read_weekly_filings(clients.pages, season=season, week=week)
        if filings.state is ReportState.UNREADABLE:
            raise Unreadable(f"week {week}")
        pages[week] = filings.state.value
        for club, rows in filings.clubs.items():
            facts.append(
                Fact("injury_reports", (season, week, club), (_spelled(rows),))
            )
            entries += len(rows or ())
    return Reading(
        season=season, scope={"weeks": pages}, entries=entries, facts=tuple(facts)
    )


FORECAST_AHEAD = 7 * 86400
"""Seconds before a kickoff its game's forecast is first read: past a week a
forecast says little more than the time of year."""

REGULAR_SEASON = 2


async def _read_weather(clients: Clients) -> Reading:
    """The forecast for each open-air regular-season game with a kickoff
    within `FORECAST_AHEAD`, read again once its model has run since or its
    kickoff or site has moved. Every other game ahead is kept with no
    forecast, and an open-air site missing from the venue table is named."""
    state = await read_season_state(clients.anonymous)
    season = state.season
    schedule = await read_nfl_season_schedule(clients.anonymous, season=season)
    now = time.time()
    ahead = {
        game.game_id: (game.scoring_period, kickoff)
        for game in schedule.games.values()
        if (kickoff := game.kickoff) is not None
        and 0 < kickoff.timestamp() - now <= FORECAST_AHEAD
    }
    if not ahead:
        raise NotDue
    sites = {}
    for week in sorted({week for week, _ in ahead.values()}):
        for site in await read_scoreboard(
            clients.anonymous,
            season=season,
            season_type=REGULAR_SEASON,
            week=week,
            max_age=0.0,
        ):
            sites[site.game_id] = site
    if missing := sorted(ahead.keys() - sites.keys()):
        raise Unreadable(f"games {missing} not on the scoreboard")
    venue_ids = {
        game_id: venue_id
        for game_id in ahead
        if (venue_id := sites[game_id].venue_id) is not None
    }
    if placeless := sorted(ahead.keys() - venue_ids.keys()):
        raise Unreadable(f"games {placeless} with no venue")
    runs: dict[str, ModelRun] = {}
    unknown: set[int] = set()
    reads: dict[int, ForecastRead] = {}
    facts: list[Fact] = []
    for kickoff, game_id in sorted(
        (kickoff, game) for game, (_, kickoff) in ahead.items()
    ):
        venue_id = venue_ids[game_id]
        covered = bool(sites[game_id].indoor) or venue_id in COVERED
        venue = None if covered else VENUES.get(venue_id)
        if venue is None:
            if not covered:
                unknown.add(venue_id)
            facts.append(Fact("forecasts", (season, game_id), (venue_id, None, None)))
            continue
        if venue.model not in runs:
            runs[venue.model] = await read_run(clients.pages, venue.model)
        run = runs[venue.model]
        kept = clients.forecasts_read.get(game_id)
        if now < run.available_at + SETTLED or (
            kept is not None
            and (kept.kickoff, kept.venue_id) == (kickoff, venue_id)
            and kept.initialised_at >= run.initialised_at
        ):
            continue
        forecast = await read_forecast(clients.pages, venue, kickoff)
        reads[game_id] = ForecastRead(run.initialised_at, kickoff, venue_id)
        facts.append(
            Fact(
                "forecasts",
                (season, game_id),
                (venue_id, venue.model, _spelled(forecast)),
            )
        )
    if unknown:
        _logger.warning("venue without coordinates", extra={"venues": sorted(unknown)})
    return Reading(
        season=season,
        scope={
            "games": len(ahead),
            "runs": {model: run.initialised_at for model, run in runs.items()},
            "unknown_venues": sorted(unknown),
        },
        entries=len(reads),
        facts=tuple(facts),
        on_kept=partial(clients.forecasts_read.update, reads),
    )


@dataclass(frozen=True, slots=True)
class Source:
    read: Callable[[Clients], Awaitable[Reading]]
    every: int
    """Seconds between its attempts, a whole number of polls, whatever came of
    the last."""


SIMULATION_EVERY = 3 * 3600
"""ESPN reruns its simulation each night and after some changes during the day,
and each read is megabytes, so eight reads a day see every run that stands for
three hours."""

SOURCES: Mapping[str, Source] = {
    TEMPLATE: Source(_read_template, every=POLL_INTERVAL),
    SIMULATION: Source(_read_simulation, every=SIMULATION_EVERY),
    INJURY_REPORT: Source(_read_injury_report, every=POLL_INTERVAL),
    WEATHER: Source(_read_weather, every=POLL_INTERVAL),
}
"""Every source the recorder reads."""


def _spelled(value: Any) -> str | None:
    """One spelling per value, so an unchanged one compares equal with what was
    kept before."""
    if value is None:
        return None
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


async def _until_stopped() -> None:
    """Serve until SIGTERM, which systemd and the launcher stop it with.
    Python leaves that signal unhandled, which would skip `serve`'s cleanup
    and leave the history's write-ahead log beside it, where it would be read
    over any record put in its place."""
    serving = asyncio.ensure_future(serve())
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, serving.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        await serving


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    asyncio.run(_until_stopped())
