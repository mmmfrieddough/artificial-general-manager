"""The Fantasy Events service.

It polls the league, notices what changed, and hands a message saying so to
whatever will carry it to the agent.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable, Container
from datetime import UTC, datetime

from espn_fantasy import (
    ActivityTopic,
    read_league,
    read_nfl_season_schedule,
    read_pending_transactions,
    read_players,
    read_recent_activity,
    read_teams,
    read_transactions,
)
from espn_fantasy.reads import DEFAULT_ACTIVITY_LIMIT
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteEventCheckpoints,
    UnknownSchema,
    open_checkpoints,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .events import (
    Change,
    Deliver,
    Names,
    Wake,
    compose,
    named_players,
    passed_over,
    unannounced,
)
from .gateway import SERVICE, DeliveryFailed, configured_delivery

ACTIVITY = "espn.activity"

POLL_INTERVAL = 300.0
"""Seconds between polls. ESPN stamps a waiver run to the millisecond, so this
has to catch a transition rather than be timed to one."""

FRESH = 0.0

PRO_TEAMS_MAX_AGE = 21600.0
"""NFL clubs' abbreviations do not change in season, and the read carrying them
is the whole season's schedule."""

OBSERVED = (
    read_league,
    read_teams,
    read_transactions,
    read_pending_transactions,
)
"""Read every poll and consumed by nothing. Deleting them as dead calls fails
no test and silently stops the league's waiver state reaching the record kept
beneath the cache."""

_logger = logging.getLogger(__name__)


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


async def serve(
    *,
    connect: Callable[[], EspnHttpClient] = open_connection,
    deliver: Deliver,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    http: EspnHttpClient | None = None
    checkpoints: SqliteEventCheckpoints | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a state file this
                # build cannot open would otherwise take the process with it.
                if http is None:
                    http = connect()
                if checkpoints is None:
                    checkpoints = open_checkpoints()
                await _poll(http, deliver, checkpoints)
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
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        if http is not None:
            await http.aclose()
        if checkpoints is not None:
            checkpoints.close()


def activity_source(installation: Installation) -> str:
    """The checkpoint name for one league's activity feed.

    The league and season are in the name because the subjects underneath it
    are one league's. Rebinding the installation would otherwise find the
    source established and every message in the new league unseen, and
    announce the whole of its recent activity.
    """
    return f"{ACTIVITY}:{installation.season}:{installation.league_id}"


async def _poll(
    http: EspnHttpClient, deliver: Deliver, checkpoints: SqliteEventCheckpoints
) -> None:
    installation = read_installation()
    source = activity_source(installation)
    where = {"season": installation.season, "league_id": installation.league_id}
    # First: a failure in one of the observed reads must not cost the detection.
    if not checkpoints.established(source):
        feed = await read_recent_activity(http, **where, max_age=FRESH)
        checkpoints.establish(
            source, (message.message_id for topic in feed for message in topic.messages)
        )
    else:
        seen = checkpoints.delivered(source)
        feed = await _unread(http, seen, **where)
        for subject in passed_over(feed, seen):
            checkpoints.record(source, subject)
        if changes := unannounced(feed, seen):
            await _announce(http, source, changes, deliver, checkpoints, **where)

    for read in OBSERVED:
        await read(http, **where, max_age=FRESH)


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


async def _announce(
    http: EspnHttpClient,
    source: str,
    changes: tuple[Change, ...],
    deliver: Deliver,
    checkpoints: SqliteEventCheckpoints,
    *,
    season: int,
    league_id: int,
) -> None:
    """Deliver one message naming every change, checkpointing them once it
    lands. A failure leaves all of them to be offered again next poll."""
    wake = await wake_for(http, changes, season=season, league_id=league_id)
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
        return
    for subject in wake.subjects:
        checkpoints.record(source, subject)


async def wake_for(
    http: EspnHttpClient, changes: tuple[Change, ...], *, season: int, league_id: int
) -> Wake:
    """The message announcing `changes`, with every team and player in them
    named."""
    league = await read_league(http, season=season, league_id=league_id)
    teams = await read_teams(http, season=season, league_id=league_id)
    players = await read_players(
        http,
        season=season,
        league_id=league_id,
        scoring_period=league.current_scoring_period,
        player_ids=named_players(changes),
    )
    nfl = await read_nfl_season_schedule(http, season=season, max_age=PRO_TEAMS_MAX_AGE)
    return compose(
        changes,
        seen_at=datetime.now(UTC),
        names=Names(
            teams={team.team_id: team for team in teams},
            players={player.player_id: player for player in players.players},
            pro_teams=nfl.teams,
        ),
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # Before the loop, and fatal: a service that polls without being able to
    # speak checkpoints events nobody has heard, and each one it marks is
    # marked for good.
    asyncio.run(serve(deliver=configured_delivery()))
