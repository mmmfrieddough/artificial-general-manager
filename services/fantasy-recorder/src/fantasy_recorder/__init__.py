"""The installation's recorder.

Each source reads on its own, every poll, and every attempt is kept in the
installation's history whatever came of it, with each value a read gave kept
where it changed. One source failing never stops another.
"""

import asyncio
import contextlib
import json
import logging
import signal
import sqlite3
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from espn_fantasy import (
    ProjectionLine,
    read_positional_ratings,
    read_season_state,
    read_template_projections,
)
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnStatusError,
    EspnTransportError,
    EspnUnreadableError,
)
from fantasy_state import (
    POLL_INTERVAL,
    RATINGS,
    REST_OF_SEASON,
    SEASON,
    TEMPLATE,
    WEEK,
    Fact,
    NotConfigured,
    Split,
    SqliteHistory,
    UnknownSchema,
    bound_league,
    open_history,
    read_credentials,
)
from fantasy_telemetry import configure, log_file

SERVICE = "fantasy-recorder"

_logger = logging.getLogger(__name__)


class NotDue(Exception):
    """The source has nothing to read now, such as the ratings with no league
    bound."""


class Refused(Exception):
    """ESPN refused the installation's credentials. Only a read made with them
    can be, so a refusal of a read made without them is not this."""


@dataclass(frozen=True, slots=True)
class Reading:
    season: int
    scope: Mapping[str, Any]
    entries: int
    facts: tuple[Fact, ...]


def _anonymous() -> EspnHttpClient:
    # Not through the installation's cache, whose record beneath it would keep
    # a copy of each template read, megabytes every poll.
    return EspnHttpClient(credentials=None)


def _member() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials)


async def serve(
    *,
    anonymous: Callable[[], EspnHttpClient] = _anonymous,
    member: Callable[[], EspnHttpClient] = _member,
    polls: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Poll until the process is stopped, or `polls` times where a caller is
    checking."""
    reads, member_reads = anonymous(), member()
    history: SqliteHistory | None = None
    attempts = 0
    try:
        while True:
            try:
                # Here rather than before the loop, because a file this build
                # cannot open would otherwise take the process with it.
                if history is None:
                    history = open_history()
            except (UnknownSchema, OSError, sqlite3.Error) as failure:
                _logger.warning("history unopened", extra={"detail": repr(failure)})
            else:
                await asyncio.gather(
                    _attempt(history, TEMPLATE, lambda: _read_template(reads)),
                    _attempt(
                        history, RATINGS, lambda: _read_ratings(reads, member_reads)
                    ),
                )
            attempts += 1
            if polls is not None and attempts >= polls:
                return
            await sleep(POLL_INTERVAL)
    finally:
        await reads.aclose()
        await member_reads.aclose()
        if history is not None:
            history.close()


async def _attempt(
    history: SqliteHistory, source: str, read: Callable[[], Awaitable[Reading]]
) -> None:
    """Read one source and keep the attempt, whatever came of it."""
    started_at = time.time()
    reading: Reading | None = None
    outcome: dict[str, Any]
    try:
        reading = await read()
    except NotDue:
        outcome = {"outcome": "not_due"}
    except Exception as failure:
        # A source's own failure, whatever it is, so it never stops another.
        _logger.warning(
            "read failed",
            exc_info=not isinstance(failure, EspnTransportError | Refused),
            extra={"source": source, "detail": repr(failure)},
        )
        outcome = {"outcome": "failed", "failure": _failure(failure)}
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


def _failure(failure: Exception) -> str:
    """What the health check tells the owner to do turns on this."""
    if isinstance(failure, Refused):
        return "refused"
    if isinstance(failure, EspnUnreadableError):
        return "unreadable"
    if isinstance(failure, EspnTransportError):
        return "transport"
    return "error"


async def _read_template(reads: EspnHttpClient) -> Reading:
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


async def _read_ratings(reads: EspnHttpClient, member_reads: EspnHttpClient) -> Reading:
    """The bound league's ratings for the current week. ESPN answers the same
    ratings whichever week is asked for, so only the current week is read."""
    league = bound_league()
    if league is None:
        raise NotDue
    try:
        read_credentials()
    except NotConfigured as unconfigured:
        raise NotDue from unconfigured
    state = await read_season_state(reads)
    try:
        ratings = await read_positional_ratings(
            member_reads,
            season=state.season,
            league_id=league.league_id,
            scoring_period=state.scoring_period,
        )
    except EspnStatusError as refusal:
        if refusal.status_code in (401, 403):
            raise Refused from refusal
        raise
    return Reading(
        season=state.season,
        scope={"week": state.scoring_period},
        entries=1,
        facts=(
            Fact("ratings", (league.league_id, state.season), (_spelled(ratings),)),
        ),
    )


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
