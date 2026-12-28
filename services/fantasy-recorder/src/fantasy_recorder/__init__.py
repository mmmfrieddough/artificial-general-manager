"""The installation's recorder.

Each source reads on its own and as often as it needs, and every attempt is
kept in the installation's history whatever came of it.
"""

import asyncio
import contextlib
import json
import logging
import math
import re
import signal
import sqlite3
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import partial
from typing import Any

from espn_fantasy import (
    SimulationRun,
    read_nfl_season_schedule,
    read_season_simulation,
    read_season_state,
)
from espn_fantasy.game_summaries import read_scoreboard
from espn_fantasy.league_state import read_feed
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnTransportError,
    ReadCache,
)
from fantasy_data import (
    COVERED,
    SETTLED,
    VENUES,
    InactiveState,
    LiveGames,
    ModelRun,
    PageClient,
    ReportState,
    SourceError,
    SourceUnreachableError,
    SourceUnreadableError,
    follow_games,
    games_for,
    headline_record,
    open_client,
    read_current_inactives,
    read_forecast,
    read_headlines,
    read_injury_listings,
    read_line,
    read_nfl_transactions,
    read_plays,
    read_run,
    read_weekly_filings,
    transaction_days,
)
from fantasy_state import (
    ACTIVITY,
    CURRENT,
    DRAFT_DAY,
    HEADLINES,
    HEADLINES_EVERY,
    INACTIVES,
    INJURY_LISTINGS,
    INJURY_REPORT,
    LEAGUE,
    LIVE,
    MATCHUPS,
    NFL_TRANSACTIONS,
    NFL_TRANSACTIONS_EVERY,
    PLAYS,
    POLL_INTERVAL,
    SIMULATION,
    TEMPLATE,
    WEATHER,
    Fact,
    Listing,
    NotConfigured,
    Reading,
    Run,
    SqliteHistory,
    UnknownSchema,
    failure_kind,
    keep,
    league_facts,
    open_espn_cache,
    open_history,
    read_bound_league,
    read_bound_matchups,
    read_credentials,
    read_installation,
    read_template,
    spelled,
)
from fantasy_telemetry import configure, log_file

SERVICE = "fantasy-recorder"

_logger = logging.getLogger(__name__)


class NotDue(Exception):
    """The source has nothing to read now, such as the injury report out of
    season."""


class Unreadable(Exception):
    """An answer that did not carry what the source reads, which is what a
    changed answer would look like."""


PART_FAILURES = (EspnTransportError, SourceError, Unreadable, sqlite3.Error)
"""What one part of a source can fail with while the rest is still read,
including an error from the file of the read cache a read goes through.
Anything else is a fault in the recorder and fails the whole attempt."""


@dataclass(frozen=True, slots=True)
class ForecastRead:
    initialised_at: float
    """When the run the forecast came from began."""

    kickoff: datetime
    venue_id: int
    fact: Fact


@dataclass(frozen=True, slots=True)
class PlaysRead:
    read_at: float
    ended: bool
    stamped: str


@dataclass(frozen=True, slots=True)
class LinesRead:
    fields: str | None
    """The play as it stood when its lines were read."""

    lined: tuple[int, ...]
    lines: str | None


@dataclass(frozen=True, slots=True)
class Clients:
    anonymous: EspnHttpClient
    logged_in: EspnHttpClient
    league: EspnHttpClient
    public: EspnHttpClient
    pages: PageClient
    keep_reports: Callable[[int, int, dict[int, str]], None] | None = None
    """Save announcements on receipt so a push during player line reads
    cannot overtake them."""

    forecasts_read: dict[int, ForecastRead] = field(default_factory=dict)
    """Each game's latest forecast read, given to the history again every poll
    so that a forecast is read once a run and still kept if the attempt that
    read it fails."""

    plays_read: dict[int, PlaysRead] = field(default_factory=dict)
    """Each game's latest read with nothing in it failing."""

    lines_read: dict[int, dict[int, LinesRead]] = field(default_factory=dict)
    """The lines last read for each play, by game and play, so a play's lines
    are read once a version."""

    pushed: dict[int, dict[int, float]] = field(default_factory=dict)
    """When a push last gave each play or changed it, by game and play."""


def _anonymous() -> EspnHttpClient:
    # Not through the installation's cache, which would store each template
    # read, megabytes every poll, for nothing: ESPN tags every answer anew, so
    # it never confirms a stored copy.
    return EspnHttpClient(credentials=None)


def _logged_in() -> EspnHttpClient:
    # Not through the cache either: a simulation read is megabytes too, and
    # ESPN never confirms one unchanged.
    return EspnHttpClient(credentials=read_credentials)


def _cache() -> ReadCache | None:
    """The installation's cache, through which a read goes with the ETag of its
    last answer and costs nothing on the wire while unchanged. Without it the
    reads still go, unconditionally."""
    try:
        return open_espn_cache()
    except (UnknownSchema, OSError, sqlite3.Error) as failure:
        _logger.warning("read cache unopened", extra={"detail": repr(failure)})
        return None


def _league() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=_cache())


def _public() -> EspnHttpClient:
    # Several sources read the season and the NFL's schedule every poll, and
    # through the cache they share one copy of each, among themselves and with
    # the installation's other processes.
    return EspnHttpClient(credentials=None, cache=_cache())


def _pages() -> PageClient:
    # Not through the shared page cache either: every read here asks afresh.
    # A redirect says on its own that NFL.com has not reached a week, so the
    # page it leads to, read at its own address, is not downloaded again.
    return open_client(follow_redirects=False)


type Follow = Callable[[PageClient], AsyncGenerator[LiveGames | None]]


async def serve(
    *,
    anonymous: Callable[[], EspnHttpClient] = _anonymous,
    logged_in: Callable[[], EspnHttpClient] = _logged_in,
    league: Callable[[], EspnHttpClient] = _league,
    public: Callable[[], EspnHttpClient] = _public,
    pages: Callable[[], PageClient] = _pages,
    follow: Follow = follow_games,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll, and follow the live games beside it, until the process is stopped,
    or for `polls` polls where a caller is checking."""
    clients = Clients(anonymous(), logged_in(), league(), public(), pages())
    history: SqliteHistory | None = None
    # Polls since each source's last attempt, taken from the history once it
    # opens so that a restart keeps each source's pace.
    since_attempt = dict.fromkeys(SOURCES, math.inf)
    attempts = 0
    following: asyncio.Task[None] | None = None
    try:
        while True:
            try:
                # Here rather than before the loop, because a file this build
                # cannot open would otherwise take the process with it.
                if history is None:
                    history = open_history()
                    following = asyncio.create_task(
                        _follow_live(history, clients, follow)
                    )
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
                    if await _attempt(history, name, clients):
                        since_attempt[name] = 0
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            for name in since_attempt:
                since_attempt[name] += 1
            await sleep(POLL_INTERVAL)
    finally:
        if following is not None:
            following.cancel()
            await asyncio.wait([following])
        await clients.anonymous.aclose()
        await clients.logged_in.aclose()
        await clients.league.aclose()
        await clients.public.aclose()
        await clients.pages.aclose()
        if history is not None:
            history.close()


async def _attempt(history: SqliteHistory, source: str, clients: Clients) -> bool:
    """Read one source and keep the attempt, whatever came of it, returning
    whether it made one: a source with no league or login to read with makes
    none."""
    started_at = time.time()
    reading: Reading | None = None
    outcome: dict[str, Any]
    try:
        if source == PLAYS:
            clients = replace(
                clients, keep_reports=partial(_keep_reports, history, started_at)
            )
        reading = await SOURCES[source].read(clients)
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
        for part, error in reading.failed.items():
            _logger.warning(
                "read failed",
                extra={"source": source, "part": part, "detail": repr(error)},
            )
    changed = None
    try:
        changed = (
            history.record_attempt(
                source=source, started_at=started_at, finished_at=time.time(), **outcome
            )
            if reading is None
            else keep(
                history,
                source=source,
                started_at=started_at,
                reading=reading,
                failure=_failure,
            )
        )
    except sqlite3.Error as failure:
        _logger.warning(
            "attempt unkept", extra={"source": source, "detail": repr(failure)}
        )
    if reading is not None:
        _logger.info(
            "read",
            extra={
                "source": source,
                "outcome": "failed" if reading.failed else "read",
                "season": reading.season,
                "entries": reading.entries,
                "changed": changed,
            },
        )
    return True


def _failure(failure: Exception) -> str:
    if isinstance(failure, SourceUnreadableError | Unreadable):
        return "unreadable"
    if isinstance(failure, SourceError):
        return "transport"
    return failure_kind(failure)


async def _read_template(clients: Clients) -> Reading:
    return await read_template(clients.public, clients.anonymous)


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
            (simulated.run_at, spelled(results)),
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


async def _read_league(clients: Clients) -> Reading:
    return await read_bound_league(clients.league, read_installation())


async def _read_matchups(clients: Clients) -> Reading:
    return await read_bound_matchups(clients.league, read_installation())


async def _read_activity(clients: Clients) -> Reading:
    """The bound league's activity feed."""
    installation = read_installation()
    season, league_id = installation.season, installation.league_id
    topics = await read_feed(clients.league, season=season, league_id=league_id)
    return Reading(
        season=season,
        scope={"league_id": league_id},
        entries=len(topics),
        facts=league_facts(season, league_id, "activity", topics),
    )


REPORT_AHEAD = 7 * 86400
"""Seconds before a kickoff its week's injury report is read from: past any
club's first filing for the game."""


async def _games(
    clients: Clients, *, after: float, until: float
) -> tuple[int, float, dict[int, tuple[int, datetime]]]:
    """The season, the time now, and each game kicking off later than `after`
    seconds from now and no later than `until`, by its id, with its week and
    kickoff. Not due with none."""
    state = await read_season_state(clients.public)
    schedule = await read_nfl_season_schedule(clients.public, season=state.season)
    now = time.time()
    games = {
        game.game_id: (game.scoring_period, kickoff)
        for game in schedule.games.values()
        if (kickoff := game.kickoff) is not None
        and after < kickoff.timestamp() - now <= until
    }
    if not games:
        raise NotDue
    return state.season, now, games


async def _read_injury_report(clients: Clients) -> Reading:
    """Each club's filing for every week with a game still to kick off within
    `REPORT_AHEAD`. A week NFL.com has not reached yet keeps nothing."""
    season, _, ahead = await _games(clients, after=0.0, until=REPORT_AHEAD)
    weeks = sorted({week for week, _ in ahead.values()})
    pages: dict[int, str] = {}
    failed: dict[str, Exception] = {}
    facts: list[Fact] = []
    entries = 0
    for week in weeks:
        try:
            filings = await read_weekly_filings(clients.pages, season=season, week=week)
            if filings.state is ReportState.UNREADABLE:
                raise Unreadable(f"week {week}")
        except PART_FAILURES as failure:
            failed[f"week {week}"] = failure
            continue
        pages[week] = filings.state.value
        for club, rows in filings.clubs.items():
            facts.append(Fact("injury_reports", (season, week, club), (spelled(rows),)))
            entries += len(rows or ())
    return Reading(
        season=season,
        scope={"weeks": pages},
        entries=entries,
        facts=tuple(facts),
        failed=failed,
    )


LISTINGS_EVERY = 3 * POLL_INTERVAL
"""Seconds between reads of ESPN's injury listings. A note is news for hours and
the feed is a third of a megabyte on the wire, so every poll would read much to
learn little."""


async def _read_injury_listings(clients: Clients) -> Reading:
    """Every player ESPN lists, while a game kicks off within `REPORT_AHEAD`. A
    player it lists no longer is kept as given nothing, unless part of the feed
    could not be read, when he may only be in that part."""
    season, _, _ = await _games(clients, after=0.0, until=REPORT_AHEAD)
    listings = await read_injury_listings(clients.pages)
    if listings.season != season:
        raise Unreadable(f"the listings are for {listings.season}")
    facts = tuple(
        Fact(
            "injury_listings",
            (season, listing.athlete_id),
            (
                spelled(
                    {
                        "entry_id": listing.entry_id,
                        "name": listing.name,
                        "club": listing.club,
                        "position": listing.position,
                        "status": listing.status,
                        "fantasy_status": listing.fantasy_status,
                        "updated_at": listing.updated_at
                        and listing.updated_at.isoformat(),
                        "injury": listing.injury,
                        "location": listing.location,
                        "detail": listing.detail,
                        "side": listing.side,
                        "return_date": listing.return_date
                        and listing.return_date.isoformat(),
                        "note": listing.note,
                        "long_note": listing.long_note,
                    }
                ),
            ),
        )
        for listing in listings.items
    )
    whole = Listing("injury_listings", (season,), frozenset(fact.key for fact in facts))
    return Reading(
        season=season,
        scope={"passed_over": listings.passed_over},
        entries=len(facts),
        facts=facts,
        listed=() if listings.passed_over else (whole,),
    )


INACTIVES_AHEAD = 3 * 3600
"""Seconds before a kickoff its clubs' inactive lists are looked for: they are
published about ninety minutes before."""


async def _read_inactives(clients: Clients) -> Reading:
    """Each club's inactive list for every week with a game still to kick off
    within `INACTIVES_AHEAD`: each player's name and position as published."""
    season, now, ahead = await _games(clients, after=0.0, until=INACTIVES_AHEAD)
    weeks = sorted({week for week, _ in ahead.values()})
    reports = await read_current_inactives(
        clients.pages, observed_at=datetime.fromtimestamp(now, UTC)
    )
    failed: dict[str, Exception] = {
        f"article published {report.published_at}": Unreadable("no game found")
        for report in reports
        if report.state is InactiveState.UNREADABLE
    }
    lists: dict[tuple[int, str], list[list[str]]] = {}
    for week in weeks:
        # Newest first, so a game two articles carry keeps the newer list.
        for game in games_for(reports, season=season, week=week):
            for club in (game.away, game.home):
                listed = sorted(
                    [player.player_name, player.position]
                    for player in game.listed
                    if player.club == club
                )
                # Every club declares inactives, so a list read as empty is an
                # article still to fill rather than a club with nobody out.
                if listed:
                    lists.setdefault((week, club), listed)
    return Reading(
        season=season,
        scope={"weeks": weeks},
        entries=sum(len(listed) for listed in lists.values()),
        facts=tuple(
            Fact("inactives", (season, week, club), (spelled(listed),))
            for (week, club), listed in lists.items()
        ),
        failed=failed,
    )


async def _read_headlines(clients: Clients) -> Reading:
    """ESPN's top NFL headlines, with their order apart, so that a change of
    order keeps no headline again."""
    season = (await read_season_state(clients.public)).season
    headlines = (await read_headlines(clients.pages)).items
    ranking = [item.headline_id for item in headlines]
    return Reading(
        season=season,
        scope={},
        entries=len(headlines),
        facts=(
            Fact("headline_rankings", (season,), (spelled(ranking),)),
            *(
                Fact(
                    "headlines",
                    (season, item.headline_id),
                    (spelled(headline_record(item)),),
                )
                for item in headlines
            ),
        ),
    )


async def _read_nfl_transactions(clients: Clients) -> Reading:
    """Every club's entry for each day of the last week. ESPN adds to a day's
    entry as the club files more."""
    season = (await read_season_state(clients.public)).season
    now = datetime.now(UTC)
    filed = (await read_nfl_transactions(clients.pages, now=now)).items
    facts = tuple(
        Fact(
            "nfl_transactions",
            (season, entry.day.isoformat(), entry.club_id),
            (entry.club, entry.description),
        )
        for entry in filed
    )
    keys = frozenset(fact.key for fact in facts)
    days = [day.isoformat() for day in transaction_days(now)]
    return Reading(
        season=season,
        scope={"days": days},
        entries=len(facts),
        facts=facts,
        # By day, so that only an entry missing from a day asked for counts as
        # withdrawn, and not one whose day has left the window.
        listed=tuple(Listing("nfl_transactions", (season, day), keys) for day in days),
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
    season, now, ahead = await _games(clients, after=0.0, until=FORECAST_AHEAD)
    failed: dict[str, Exception] = {}
    places: dict[int, tuple[int, bool]] = {}
    for week in sorted({week for week, _ in ahead.values()}):
        try:
            sites = await read_scoreboard(
                clients.anonymous,
                season=season,
                season_type=REGULAR_SEASON,
                week=week,
                max_age=0.0,
            )
        except PART_FAILURES as failure:
            failed[f"week {week}"] = failure
            continue
        for site in sites:
            if site.venue_id is not None:
                places[site.game_id] = (site.venue_id, bool(site.indoor))
    runs: dict[str, ModelRun | None] = {}
    down: set[str] = set()
    unknown: set[int] = set()
    facts: list[Fact] = []
    reads = 0
    for kickoff, game_id in sorted(
        (kickoff, game) for game, (_, kickoff) in ahead.items()
    ):
        if game_id not in places:
            if f"week {ahead[game_id][0]}" not in failed:
                failed[f"game {game_id}"] = Unreadable("not placed on the scoreboard")
            continue
        venue_id, indoor = places[game_id]
        # A retractable roof counts as covered: it opens only in fair weather.
        covered = indoor or venue_id in COVERED
        venue = None if covered else VENUES.get(venue_id)
        if venue is None:
            if not covered:
                unknown.add(venue_id)
            facts.append(Fact("forecasts", (season, game_id), (venue_id, None, None)))
            continue
        if venue.model not in runs:
            try:
                runs[venue.model] = await read_run(clients.pages, venue.model)
            except PART_FAILURES as failure:
                runs[venue.model] = None
                failed[venue.model] = failure
        run = runs[venue.model]
        if run is None or venue.model in down:
            continue
        last = clients.forecasts_read.get(game_id)
        if (
            last is not None
            and (last.kickoff, last.venue_id) == (kickoff, venue_id)
            and last.initialised_at >= run.initialised_at
        ):
            # Given again, so that one read in an attempt that went unkept
            # is kept by this one.
            facts.append(last.fact)
            continue
        if now < run.available_at + SETTLED:
            continue
        try:
            forecast = await read_forecast(clients.pages, venue, kickoff)
        except SourceUnreadableError as failure:
            failed[f"game {game_id}"] = failure
            continue
        except PART_FAILURES as failure:
            # The model's forecasts are failing, each after its own timeout.
            failed[f"game {game_id}"] = failure
            down.add(venue.model)
            continue
        fact = Fact(
            "forecasts", (season, game_id), (venue_id, venue.model, spelled(forecast))
        )
        clients.forecasts_read[game_id] = ForecastRead(
            run.initialised_at, kickoff, venue_id, fact
        )
        facts.append(fact)
        reads += 1
    if unknown:
        _logger.warning("venue without coordinates", extra={"venues": sorted(unknown)})
    return Reading(
        season=season,
        scope={
            "games": len(ahead),
            "runs": {
                model: run.initialised_at
                for model, run in runs.items()
                if run is not None
            },
            "unknown_venues": sorted(unknown),
        },
        entries=reads,
        facts=tuple(facts),
        failed=failed,
    )


PLAYS_FOR = 7 * 86400
"""Seconds after its kickoff a game's plays are read for: past the Wednesday
after its week, when ESPN republishes the games it has corrected."""

REREAD = 3600
"""Seconds between reads of a game whose list ESPN has closed, which is how
closely a correction made after the game is dated."""


LIST_BEHIND = 180
"""Seconds a push can run ahead of a game's play list, which takes about a
minute to show a play."""


_ANNOUNCEMENT = re.compile(r"\binjur(?:y|ies|ed)\b|\bhas returned\b", re.IGNORECASE)


def _keep_reports(
    history: SqliteHistory,
    started_at: float,
    season: int,
    game_id: int,
    reports: dict[int, str],
) -> None:
    previous = {
        change.play_id: change.text
        for change in history.play_report_changes(season=season, game_id=game_id)
        if change.source == PLAYS
    }
    changes = tuple(
        Fact("play_reports", (season, game_id, PLAYS, play), (reports.get(play),))
        for play in reports.keys() | previous.keys()
        if reports.get(play) != previous.get(play)
    )
    if changes:
        # A later start time here would make history discard the plays
        # from this same poll as stale when they arrive.
        keep(
            history,
            source=PLAYS,
            started_at=started_at,
            reading=Reading(
                season=season,
                scope={"reports": game_id},
                entries=len(reports),
                facts=changes,
            ),
        )


async def _read_plays(clients: Clients) -> Reading:
    """Every play of each game kicked off within `PLAYS_FOR`, read every poll
    until ESPN closes the game's list and every `REREAD` after. Each play is
    kept as ESPN changes it, one ESPN takes out of the list is kept as
    removed, and a player's own line for a play is read once a version. A copy
    of a list older than one already read is passed over, and a play pushed
    within `LIST_BEHIND`, which the list may not have yet or may have as it
    was, is left to the next read."""
    season, now, played = await _games(clients, after=-PLAYS_FOR, until=0.0)
    for by_game in (clients.lines_read, clients.pushed):
        for game_id in by_game.keys() - played.keys():
            del by_game[game_id]
    due = sorted(
        (last is not None and last.ended, -kickoff.timestamp(), game_id)
        for game_id, (_, kickoff) in played.items()
        if (last := clients.plays_read.get(game_id)) is None
        or not last.ended
        or now - last.read_at >= REREAD
    )
    if not due:
        raise NotDue
    failed: dict[str, Exception] = {}
    facts: list[Fact] = []
    listed: list[Listing] = []
    asked: dict[int, float] = {}
    games: list[int] = []
    older: list[int] = []
    line_reads = 0
    entries = 0
    down = False

    def ahead(game_id: int) -> set[int]:
        """The plays pushed too lately for the list just read to be relied on."""
        return {
            play_id
            for play_id, at in clients.pushed.get(game_id, {}).items()
            if asked[game_id] - at < LIST_BEHIND
        }

    for _, _, game_id in due:
        asked[game_id] = time.time()
        try:
            game = await read_plays(clients.pages, game_id)
        except SourceUnreachableError as failure:
            # Every read after it would wait out its own timeout too.
            failed[f"game {game_id}"] = failure
            break
        except PART_FAILURES as failure:
            failed[f"game {game_id}"] = failure
            continue
        last = clients.plays_read.get(game_id)
        if last is not None and game.stamped < last.stamped:
            older.append(game_id)
            continue
        # A list behind on stats can still be first with an announcement.
        assert clients.keep_reports is not None
        clients.keep_reports(
            season,
            game_id,
            {
                play.play_id: text
                for play in game.plays
                if _ANNOUNCEMENT.search(text := play.fields.get("text", ""))
            },
        )
        lines_read = clients.lines_read.setdefault(game_id, {})
        whole = True
        for play in game.plays:
            fields = spelled(play.fields)
            lines = None
            read = lines_read.get(play.play_id)
            if read is not None and (read.fields, read.lined) == (fields, play.lined):
                lines = read.lines
            elif play.lined:
                try:
                    lines = spelled(
                        {
                            player: await read_line(
                                clients.pages,
                                game_id=game_id,
                                play_id=play.play_id,
                                player_id=player,
                            )
                            for player in play.lined
                        }
                    )
                except SourceUnreachableError as failure:
                    failed[f"play {play.play_id}"] = failure
                    whole, down = False, True
                    break
                except PART_FAILURES as failure:
                    failed[f"play {play.play_id}"] = failure
                    whole = False
                    continue
                line_reads += len(play.lined)
                lines_read[play.play_id] = LinesRead(fields, play.lined, lines)
            facts.append(
                Fact("plays", (season, game_id, play.play_id), (fields, lines))
            )
        listed.append(
            Listing(
                "plays",
                (season, game_id),
                frozenset((season, game_id, play.play_id) for play in game.plays),
            )
        )
        entries += len(game.plays)
        if whole:
            # A closed list is read hourly, which would leave a play passed
            # over below as the push gave it for that long.
            clients.plays_read[game_id] = PlaysRead(
                now, game.ended and not ahead(game_id), game.stamped
            )
            games.append(game_id)
        if down:
            break
    # Last, since a push can land while the lists are read.
    pushed = {
        (season, game_id, play_id) for game_id in asked for play_id in ahead(game_id)
    }
    return Reading(
        season=season,
        scope={"games": games, "older_copies": older, "line_reads": line_reads},
        entries=entries,
        facts=tuple(fact for fact in facts if fact.key not in pushed),
        failed=failed,
        listed=tuple(replace(one, keys=one.keys | pushed) for one in listed),
    )


HEARD_EVERY = 30
"""Seconds between attempts kept while a game is under way and nothing changes,
which tell a quiet game from a lost connection."""

LONGEST_PAUSE = 60.0
"""Seconds the wait to connect again can grow to while connections fail. One that
lasted this long starts the wait over."""


@dataclass(slots=True)
class Pushed:
    """What the pushes gave last, across connections, so that a new one's whole
    document keeps only what differs."""

    values: dict[tuple[str, tuple[int, ...]], str | None] = field(default_factory=dict)
    """By table, and by key there without the season."""

    reports: dict[tuple[int, str, int], str | None] = field(default_factory=dict)
    """By game, source, and play. None means the copy had no announcement.
    A missing key leaves any earlier report in force."""

    under_way: set[int] = field(default_factory=set)


async def _follow_live(
    history: SqliteHistory, clients: Clients, follow: Follow
) -> None:
    """Keep what ESPN pushes about the week's games as it comes, connecting
    again whenever a connection ends or fails."""
    last = Pushed()
    pause = 1.0
    while True:
        started_at = time.time()
        failed = False
        try:
            await _keep_live(history, clients, follow, last)
        except Exception as failure:
            # Whatever it is, so that a failure never ends the following.
            failed = True
            kind = _failure(failure)
            _logger.warning(
                "read failed",
                exc_info=kind == "error",
                extra={"source": LIVE, "detail": repr(failure)},
            )
            if isinstance(failure, sqlite3.Error):
                # What was given may not have been kept.
                last = Pushed()
            with contextlib.suppress(sqlite3.Error):
                history.record_attempt(
                    source=LIVE,
                    started_at=started_at,
                    finished_at=time.time(),
                    outcome="failed",
                    failure=kind,
                )
        if not failed or time.time() - started_at >= LONGEST_PAUSE:
            pause = 1.0
        await asyncio.sleep(pause)
        if failed:
            pause = min(2 * pause, LONGEST_PAUSE)


async def _keep_live(
    history: SqliteHistory, clients: Clients, follow: Follow, last: Pushed
) -> None:
    """Keep one connection's states, each with what changed since the last."""
    season = (await read_season_state(clients.public)).season
    kept_at = 0.0
    latest = history.latest_attempt()
    previous = latest and history.last_kept(
        source=LIVE, season=season, at=latest.attempt_id
    )
    message = (previous.scope or {}).get("message", 0) if previous else 0
    async with contextlib.aclosing(follow(clients.pages)) as states:
        async for live in states:
            # The subscription starts at a saved copy and replays what
            # followed. An older copy can look like a retracted report.
            if live is not None:
                if live.message < message:
                    continue
                message = live.message
            now = time.time()
            facts, listed = (
                _live_facts(history, clients, live, season, last)
                if live is not None
                else ([], [])
            )
            quiet = HEARD_EVERY if last.under_way else POLL_INTERVAL
            if not facts and not listed and now - kept_at < quiet:
                continue
            keep(
                history,
                source=LIVE,
                started_at=now,
                reading=Reading(
                    season=season,
                    scope={
                        "sent_at": live.sent_at if live else None,
                        "message": message,
                    },
                    entries=len(facts),
                    facts=tuple(facts),
                    listed=tuple(listed),
                ),
            )
            kept_at = now


def _live_facts(
    history: SqliteHistory,
    clients: Clients,
    live: LiveGames,
    season: int,
    last: Pushed,
) -> tuple[list[Fact], list[Listing]]:
    """What differs from `last`, which is brought up to this state. The plays
    are those of a game under way now or a state ago, since a finished game's
    are its play list's to correct."""
    facts = []
    listed = []
    # A past week's games are pushed no more.
    last.values = {
        (table, ids): value
        for (table, ids), value in last.values.items()
        if ids[0] in live.games
    }

    def changed(table: str, key: tuple[int, ...], value: str | None) -> bool:
        if last.values.get((table, key)) == value:
            return False
        last.values[table, key] = value
        return True

    visible: dict[tuple[int, str, int], str | None] = {}
    for game_id, game in live.games.items():
        state = spelled(game.state)
        if changed("live_games", (game_id,), state):
            facts.append(Fact("live_games", (season, game_id), (state,)))
        # An empty listing can withdraw a report kept before a restart.
        if changed("live_injuries", (game_id,), spelled(game.injuries)):
            reports = [
                Fact("live_injuries", (season, game_id, player), (spelled(report),))
                for player, report in game.injuries.items()
            ]
            facts.extend(reports)
            listed.append(
                Listing(
                    "live_injuries",
                    (season, game_id),
                    frozenset(report.key for report in reports),
                )
            )
        for (source, play_id), text in game.descriptions.items():
            report_key = (game_id, source, play_id)
            key_in_history = (season, *report_key)
            description = text if _ANNOUNCEMENT.search(text) else None
            visible[report_key] = description
            if report_key in last.reports:
                prior = last.reports[report_key]
            else:
                prior, *_ = history.latest_values("play_reports", key_in_history) or (
                    None,
                )
            if description != prior:
                facts.append(Fact("play_reports", key_in_history, (description,)))
        if not game.under_way and game_id not in last.under_way:
            continue
        for play_id, fields in game.plays.items():
            play = spelled(fields)
            if not changed("plays", (game_id, play_id), play):
                continue
            key = (season, game_id, play_id)
            previous, *_ = history.latest_values("plays", key) or (None,)
            if previous is not None and fields.items() <= json.loads(previous).items():
                # The play list already gave this, with fields a push lacks.
                continue
            clients.pushed.setdefault(game_id, {})[play_id] = time.time()
            # Without the players' lines kept beside the list's copy, which were
            # for the play as it was.
            facts.append(Fact("plays", key, (play, None)))
    last.reports = visible
    last.under_way = {game_id for game_id, game in live.games.items() if game.under_way}

    lines: dict[tuple[int, ...], str | None] = {
        ids: spelled(line) for ids, line in live.stats.items()
    }
    # A player's line goes when ESPN gives his only play to another.
    lines |= dict.fromkeys(
        ids
        for table, ids in last.values
        if table == "live_stats" and ids[0] in last.under_way and ids not in lines
    )
    for ids, stats in lines.items():
        if changed("live_stats", ids, stats):
            facts.append(Fact("live_stats", (season, *ids), (stats,)))
    return facts, listed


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
    # Ahead of the league, whose trade records name no players where two other
    # teams trade: the feed that names them is then already kept.
    ACTIVITY: Source(_read_activity, every=POLL_INTERVAL),
    LEAGUE: Source(_read_league, every=POLL_INTERVAL),
    MATCHUPS: Source(_read_matchups, every=POLL_INTERVAL),
    INJURY_REPORT: Source(_read_injury_report, every=POLL_INTERVAL),
    INACTIVES: Source(_read_inactives, every=POLL_INTERVAL),
    INJURY_LISTINGS: Source(_read_injury_listings, every=LISTINGS_EVERY),
    HEADLINES: Source(_read_headlines, every=HEADLINES_EVERY),
    NFL_TRANSACTIONS: Source(_read_nfl_transactions, every=NFL_TRANSACTIONS_EVERY),
    WEATHER: Source(_read_weather, every=POLL_INTERVAL),
    PLAYS: Source(_read_plays, every=POLL_INTERVAL),
}
"""Every source the recorder polls."""

READ_EVERY: Mapping[str, int] = {
    **{name: source.every for name, source in SOURCES.items()},
    LIVE: POLL_INTERVAL,
}
"""The longest each source goes between attempts, the live games among them."""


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
