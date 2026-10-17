"""The Fantasy Events service.

It polls the league, notices what changed, and hands a message saying so to
whatever will carry it to the agent.
"""

import asyncio
import logging
import sqlite3
from collections.abc import (
    Awaitable,
    Callable,
    Collection,
    Container,
    Mapping,
    Sequence,
)
from datetime import UTC, datetime, timedelta

import httpx
from espn_fantasy import (
    NFL_SCHEDULE_MAX_AGE,
    ActivityTopic,
    Player,
    Transaction,
    check_connection,
    read_league,
    read_nfl_season_schedule,
    read_pending_transactions,
    read_players,
    read_recent_activity,
    read_roster,
    read_teams,
    read_transactions,
)
from espn_fantasy.games_feed import open_site_client
from espn_fantasy.reads import DEFAULT_ACTIVITY_LIMIT
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnStatusError,
    EspnTransportError,
)
from fantasy_data import (
    CACHE_SOURCE,
    FINAL_WEEK,
    PageClient,
    SourceError,
    open_client,
    read_weekly_report,
)
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteEventCheckpoints,
    UnknownSchema,
    open_checkpoints,
    open_espn_cache,
    open_read_cache,
    open_snapshots,
    read_credentials,
    read_installation,
    state_path,
)
from fantasy_telemetry import configure, log_file

from .cadence import report_week, weekly_report_checks
from .events import (
    CREDENTIALS,
    FEED,
    INJURY_REPORT,
    OFFERS,
    REPORT_CHECKS,
    SETTINGS,
    STATUS,
    VOTES,
    Change,
    Deliver,
    Names,
    OfferEnded,
    ReportChange,
    StatusChange,
    VoteCast,
    Wake,
    compose,
    connection_wake,
    credentials_change,
    named_players,
    offers_ended,
    passed_over,
    report_changes,
    settings_messages,
    status_changes,
    unannounced,
    under_review,
    veto_votes,
    vote_subject,
    watched_before,
    watched_in,
)
from .gateway import SERVICE, DeliveryFailed, configured_delivery
from .snapshots import Snapshots

POLL_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a waiver run to the millisecond, so this
has to catch a transition rather than be timed to one."""

FRESH = 0.0

OBSERVED = (read_teams,)
"""Read every poll and consumed by nothing. Deleting them as dead calls fails
no test and silently stops the league's state reaching the record kept beneath
the cache."""

KINDS = (
    FEED,
    SETTINGS,
    OFFERS,
    VOTES,
    CREDENTIALS,
    STATUS,
    INJURY_REPORT,
    REPORT_CHECKS,
)

_logger = logging.getLogger(__name__)


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


def open_pages() -> PageClient:
    return open_client(open_read_cache(state_path(), source=CACHE_SOURCE))


async def serve(
    *,
    connect: Callable[[], EspnHttpClient] = open_connection,
    deliver: Deliver,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    site: Callable[[], httpx.AsyncClient] = open_site_client,
    pages: Callable[[], PageClient] = open_pages,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    http: EspnHttpClient | None = None
    football: PageClient | None = None
    checkpoints: SqliteEventCheckpoints | None = None
    snapshots: Snapshots | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a state file this
                # build cannot open would otherwise take the process with it.
                if http is None:
                    http = connect()
                if football is None:
                    football = pages()
                if checkpoints is None:
                    checkpoints = open_checkpoints()
                await _poll(http, football, deliver, checkpoints, now=now())
            except NotConfigured as absent:
                _logger.info(
                    "waiting for an installation", extra={"detail": absent.detail}
                )
            except (
                EspnTransportError,
                OSError,
                UnknownSchema,
                sqlite3.Error,
            ) as failure:
                # systemd stops restarting a unit that keeps failing, so a
                # poll lost to one of these must not take the process with it.
                _logger.warning("poll failed", extra={"detail": str(failure)})
            if http is not None:
                # Apart from the league's poll, so that neither costs the other.
                try:
                    if snapshots is None:
                        snapshots = Snapshots(open_snapshots(), site(), now=now)
                    await snapshots.poll(http, season=read_installation().season)
                except NotConfigured:
                    pass
                except (
                    EspnTransportError,
                    OSError,
                    UnknownSchema,
                    sqlite3.Error,
                ) as failure:
                    _logger.warning("snapshot failed", extra={"detail": str(failure)})
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        if http is not None:
            await http.aclose()
        if football is not None:
            await football.aclose()
        if checkpoints is not None:
            checkpoints.close()
        if snapshots is not None:
            await snapshots.aclose()


def checkpoint_source(kind: str, installation: Installation) -> str:
    """The checkpoint name for one league's source of `kind`.

    The league and season are in the name because the subjects underneath it
    are one league's. Rebinding the installation would otherwise find the
    source established and every subject in the new league unseen, and
    announce the whole of its recent activity.
    """
    return f"{kind}:{installation.season}:{installation.league_id}"


async def _poll(
    http: EspnHttpClient,
    football: PageClient,
    deliver: Deliver,
    checkpoints: SqliteEventCheckpoints,
    *,
    now: datetime,
) -> None:
    installation = read_installation()
    sources = {kind: checkpoint_source(kind, installation) for kind in KINDS}
    where = {"season": installation.season, "league_id": installation.league_id}
    credentials = checkpoints.delivered(sources[CREDENTIALS])
    # First: a failure in one of the observed reads must not cost the detection.
    try:
        changes, quiet = await _feed_changes(http, checkpoints, sources, **where)
    except EspnStatusError as failure:
        refused = credentials_change(credentials, refused=True)
        if failure.status_code == 401 and refused is not None:
            # The feed's 401 has an error type of its own that is not known to
            # mean a stale pair, so the league read decides.
            checked = await check_connection(
                http,
                **where,
                swid=read_credentials().swid,
                expected_team_id=installation.team_id,
            )
            if checked.health == "invalid":
                refusal = connection_wake(
                    refused, seen_at=datetime.now(UTC), detail=checked.detail
                )
                if await _delivered(refusal, deliver):
                    checkpoints.record(sources[CREDENTIALS], refused)
        raise
    restored = credentials_change(credentials, refused=False)
    ended, votes, pending = await _transaction_changes(
        http, checkpoints, sources, installation
    )
    watched = await _watched(http, installation, pending)
    statuses: tuple[StatusChange, ...] = ()
    reports: tuple[ReportChange, ...] = ()
    report_check: str | None = None
    if watched is not None:
        players, ids = watched
        seen = checkpoints.delivered(sources[STATUS])
        statuses, readings = status_changes(players, seen, watched=ids)
        # These readings announce nothing, so they are kept whatever delivery
        # does.
        for subject in readings:
            checkpoints.record(sources[STATUS], subject)
        reports, report_check = await _report_changes(
            http,
            football,
            checkpoints,
            sources,
            installation,
            watched,
            settled=watched_before(seen),
            now=now,
        )

    wake: Wake | None = None
    if changes or ended or votes or statuses or reports:
        wake = await wake_for(
            http,
            changes,
            ended,
            votes,
            statuses,
            reports,
            reviewing=under_review(pending or ()),
            credentials=restored,
            report_check=report_check,
            **where,
        )
    elif restored is not None:
        wake = connection_wake(restored, seen_at=datetime.now(UTC))
    if wake is not None:
        if not await _delivered(wake, deliver):
            # Quiet messages are held back with the changes: one recorded ahead
            # of an undelivered change would stop the next read's paging short
            # of it.
            quiet = ()
        else:
            for kind, subjects in wake.subjects.items():
                for subject in subjects:
                    checkpoints.record(sources[kind], subject)
    for subject in quiet:
        checkpoints.record(sources[FEED], subject)

    for read in OBSERVED:
        await read(http, **where, max_age=FRESH)


async def _feed_changes(
    http: EspnHttpClient,
    checkpoints: SqliteEventCheckpoints,
    sources: Mapping[str, str],
    *,
    season: int,
    league_id: int,
) -> tuple[tuple[Change, ...], tuple[str, ...]]:
    """The feed's unannounced changes, and the messages that wake nothing.

    Settings are checkpointed under a source of their own, established the
    first time the feed is read for them. A feed source established without one
    takes the settings already in the feed as known rather than as news.
    """
    if not checkpoints.established(sources[FEED]):
        feed = await read_recent_activity(
            http, season=season, league_id=league_id, max_age=FRESH
        )
        checkpoints.establish(
            sources[FEED],
            (message.message_id for topic in feed for message in topic.messages),
        )
        checkpoints.establish(sources[SETTINGS], settings_messages(feed))
        return (), ()
    seen = checkpoints.delivered(sources[FEED]) | checkpoints.delivered(
        sources[SETTINGS]
    )
    feed = await _unread(http, seen, season=season, league_id=league_id)
    if not checkpoints.established(sources[SETTINGS]):
        known = settings_messages(feed)
        checkpoints.establish(sources[SETTINGS], known)
        seen.update(known)
    return unannounced(feed, seen), passed_over(feed, seen)


async def _transaction_changes(
    http: EspnHttpClient,
    checkpoints: SqliteEventCheckpoints,
    sources: Mapping[str, str],
    installation: Installation,
) -> tuple[
    tuple[OfferEnded, ...], tuple[VoteCast, ...], tuple[Transaction, ...] | None
]:
    """The owner's offers that ended, the veto votes cast, and what is pending,
    from the two transaction views, or none of them where those views could not
    be read: the feed's own changes go out whatever they do."""
    try:
        return await _read_transaction_changes(http, checkpoints, sources, installation)
    except EspnTransportError as failure:
        _logger.warning("transaction views unread", extra={"detail": str(failure)})
        return (), (), None


async def _read_transaction_changes(
    http: EspnHttpClient,
    checkpoints: SqliteEventCheckpoints,
    sources: Mapping[str, str],
    installation: Installation,
) -> tuple[tuple[OfferEnded, ...], tuple[VoteCast, ...], tuple[Transaction, ...]]:
    where = {"season": installation.season, "league_id": installation.league_id}
    league = await read_league(http, **where, max_age=FRESH)
    # The history answers for one scoring period, and an ending filed just
    # before the week turned over is in the one that has closed.
    periods = range(
        max(league.first_scoring_period, league.current_scoring_period - 1),
        league.current_scoring_period + 1,
    )
    history = [
        record
        for period in periods
        for record in await read_transactions(
            http, **where, scoring_period=period, max_age=FRESH
        )
    ]
    ended: tuple[OfferEnded, ...] = ()
    if not checkpoints.established(sources[OFFERS]):
        checkpoints.establish(
            sources[OFFERS], (record.transaction_id for record in history)
        )
    else:
        ended = offers_ended(
            history,
            checkpoints.delivered(sources[OFFERS]),
            team_id=installation.team_id,
        )

    pending = await read_pending_transactions(
        http,
        season=installation.season,
        league_id=installation.league_id,
        max_age=FRESH,
    )
    reviewing = under_review(pending)
    votes: tuple[VoteCast, ...] = ()
    if not checkpoints.established(sources[VOTES]):
        checkpoints.establish(
            sources[VOTES],
            (
                vote_subject(one.record, one.team_id)
                for one in veto_votes(reviewing, ())
            ),
        )
    else:
        votes = veto_votes(reviewing, checkpoints.delivered(sources[VOTES]))
    return ended, votes, pending


async def _watched(
    http: EspnHttpClient,
    installation: Installation,
    pending: tuple[Transaction, ...] | None,
) -> tuple[tuple[Player, ...], Collection[int] | None] | None:
    """The watched players as read now, and who is watched, or nothing where
    they could not be read. Without `pending`, the players it would add are
    not read and who is watched is unknown, so nobody stops being watched."""
    where = {"season": installation.season, "league_id": installation.league_id}
    try:
        roster = await read_roster(
            http, **where, team_id=installation.team_id, max_age=FRESH
        )
        read = {entry.player.player_id: entry.player for entry in roster.entries}
        others = watched_in(pending or (), team_id=installation.team_id) - read.keys()
        if others:
            league = await read_league(http, **where)
            found = await read_players(
                http,
                season=installation.season,
                league_id=installation.league_id,
                scoring_period=league.current_scoring_period,
                player_ids=sorted(others),
                max_age=FRESH,
            )
            read |= {player.player_id: player for player in found.players}
    except EspnTransportError as failure:
        _logger.warning("player status unread", extra={"detail": str(failure)})
        return None
    return tuple(read.values()), None if pending is None else read.keys() | others


async def _report_changes(
    http: EspnHttpClient,
    football: PageClient,
    checkpoints: SqliteEventCheckpoints,
    sources: Mapping[str, str],
    installation: Installation,
    watched: tuple[tuple[Player, ...], Collection[int] | None],
    *,
    settled: Collection[int],
    now: datetime,
) -> tuple[tuple[ReportChange, ...], str | None]:
    """The watched players' changes on the weekly injury report, and the check
    that found them, where the latest scheduled check has not been made.

    A check that announces nothing is recorded here, and so is one the page
    refused, which the next check makes up for. One that announces something
    is recorded with what it announced, so a refused delivery is offered again
    from the page this check fetched.
    """
    try:
        schedule = await read_nfl_season_schedule(
            http, season=installation.season, max_age=NFL_SCHEDULE_MAX_AGE
        )
    except EspnTransportError as failure:
        _logger.warning("injury report unscheduled", extra={"detail": str(failure)})
        return (), None
    due = weekly_report_checks(
        start=now - timedelta(days=1), end=now, schedule=schedule
    )
    if not due:
        return (), None
    check = due[-1].isoformat()
    if check in checkpoints.delivered(sources[REPORT_CHECKS]):
        return (), None
    week = report_week(now, schedule)
    changes: tuple[ReportChange, ...] = ()
    if week is not None and week <= FINAL_WEEK:
        try:
            report = await read_weekly_report(
                football,
                season=installation.season,
                week=week,
                observed_at=now,
                max_age=(now - due[-1]).total_seconds(),
            )
        except (SourceError, OSError, sqlite3.Error) as failure:
            _logger.warning("injury report unread", extra={"detail": str(failure)})
            report = None
        if report is not None:
            players, ids = watched
            changes, quiet = report_changes(
                report,
                players,
                checkpoints.delivered(sources[INJURY_REPORT]),
                watched=ids,
                settled=settled,
                clubs=schedule.teams,
            )
            for subject in quiet:
                checkpoints.record(sources[INJURY_REPORT], subject)
    if changes:
        return changes, check
    checkpoints.record(sources[REPORT_CHECKS], check)
    return (), None


async def _unread(
    http: EspnHttpClient, seen: Container[str], *, season: int, league_id: int
) -> tuple[ActivityTopic, ...]:
    """The feed back to the newest message already recorded, a page at a time,
    so a backlog longer than one page is not lost behind it."""
    topics: dict[str, ActivityTopic] = {}
    while True:
        page = await read_recent_activity(
            http,
            season=season,
            league_id=league_id,
            offset=len(topics),
            max_age=FRESH,
        )
        # A topic filed while paging shifts the next page by one, repeating
        # the last topic of this one.
        topics |= {topic.topic_id: topic for topic in page}
        if len(page) < DEFAULT_ACTIVITY_LIMIT or any(
            message.message_id in seen for topic in page for message in topic.messages
        ):
            return tuple(topics.values())


async def _delivered(wake: Wake, deliver: Deliver) -> bool:
    """Whether `wake` landed."""
    try:
        await deliver(wake)
    except DeliveryFailed as failure:
        # Nothing here distinguishes a refusal worth retrying from one that is
        # not: an injection is the same shape every time, so a rejection is a
        # fact about this installation rather than about this message, and it
        # will still be true for the next one.
        _logger.warning(
            "activity undelivered", extra={"key": wake.key, "detail": str(failure)}
        )
        return False
    return True


async def wake_for(
    http: EspnHttpClient,
    changes: tuple[Change, ...],
    offers: tuple[OfferEnded, ...] = (),
    votes: tuple[VoteCast, ...] = (),
    statuses: tuple[StatusChange, ...] = (),
    reports: tuple[ReportChange, ...] = (),
    *,
    reviewing: Sequence[Transaction] = (),
    credentials: str | None = None,
    report_check: str | None = None,
    season: int,
    league_id: int,
) -> Wake:
    """The message announcing what it is given, with every team and player in it
    named. Without the trades under review, an acceptance goes out without its
    review end."""
    league = await read_league(http, season=season, league_id=league_id)
    teams = await read_teams(http, season=season, league_id=league_id)
    players = await read_players(
        http,
        season=season,
        league_id=league_id,
        scoring_period=league.current_scoring_period,
        player_ids=named_players(changes, offers, votes),
    )
    nfl = await read_nfl_season_schedule(
        http, season=season, max_age=NFL_SCHEDULE_MAX_AGE
    )
    return compose(
        changes,
        offers,
        votes,
        statuses,
        reports,
        seen_at=datetime.now(UTC),
        names=Names(
            teams={team.team_id: team for team in teams},
            players={
                **{one.player.player_id: one.player for one in statuses},
                **{one.player.player_id: one.player for one in reports},
                **{player.player_id: player for player in players.players},
            },
            pro_teams=nfl.teams,
            under_review=reviewing,
            veto_votes_required=league.trade.veto_votes_required,
        ),
        credentials=credentials,
        report_check=report_check,
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # Before the loop, and fatal: a service that polls without being able to
    # speak checkpoints events nobody has heard, and each one it marks is
    # marked for good.
    asyncio.run(serve(deliver=configured_delivery()))
