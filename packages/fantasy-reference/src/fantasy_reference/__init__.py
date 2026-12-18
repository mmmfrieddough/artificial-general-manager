"""The current fantasy reference: the league as one outer turn finds it.

Assembled and rendered when a turn is being prepared, from the canonical state
the source integrations already share.
"""

import asyncio
import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from espn_fantasy.games_feed import open_site_client
from espn_fantasy.transport import EspnHttpClient
from fantasy_data import open_shared_client
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteActivityTopics,
    SqliteHistory,
    SqliteProjectionObservations,
    UnknownSchema,
    open_activity_topics,
    open_espn_cache,
    open_history,
    open_model_runs,
    open_projections,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .assembly import DatasetState, Inactives, Snapshot, SourceNote, assemble
from .render import CLOSING, OPENING, render
from .tape import Tape

SERVICE = "fantasy-reference"

_logger = logging.getLogger(__name__)

__all__ = [
    "CLOSING",
    "OPENING",
    "SERVICE",
    "DatasetState",
    "Inactives",
    "Snapshot",
    "SourceNote",
    "Tape",
    "assemble",
    "build",
    "main",
    "render",
]


def _projections() -> SqliteProjectionObservations | None:
    """None where the record cannot be opened: the reference then renders
    ESPN's figures with no times beside them."""
    try:
        return open_projections()
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning(
            "projection observations unavailable", extra={"detail": str(failure)}
        )
        return None


def _activity(installation: Installation) -> SqliteActivityTopics | None:
    """None where the store cannot be opened: the feed is then read back over
    the whole window."""
    try:
        return open_activity_topics(installation.team_id)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("activity topics unavailable", extra={"detail": str(failure)})
        return None


def _history() -> SqliteHistory | None:
    """None where the recorder's history cannot be opened, as before its first
    read: the league's settings and standings are then shown as unavailable."""
    try:
        return open_history(readonly=True)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("history unavailable", extra={"detail": str(failure)})
        return None


async def _assemble(installation: Installation) -> Snapshot:
    # Composed the way every process in this installation composes it, or they
    # stop sharing documents and their combined traffic outgrows the policy the
    # transport is sized for.
    http = EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())
    projections = _projections()
    activity = _activity(installation)
    recorded = _history()
    football = open_shared_client()
    site = open_site_client()
    try:
        snapshot = await assemble(
            http,
            installation,
            projections,
            football,
            site,
            activity=activity,
            recorded=recorded,
        )
    finally:
        await http.aclose()
        await football.aclose()
        await site.aclose()
        if projections is not None:
            projections.close()
        if activity is not None:
            activity.close()
        if recorded is not None:
            recorded.close()
    _keep_run(installation, snapshot)
    return snapshot


def _keep_run(installation: Installation, snapshot: Snapshot) -> None:
    """Keep the turn's season odds as what the model said then. A run that
    cannot be kept costs the record that run and the turn nothing."""
    outlook = snapshot.season
    if outlook is None or outlook.odds is None or outlook.model is None:
        return
    try:
        with closing(open_model_runs()) as runs:
            runs.record(
                season=installation.season,
                league_id=installation.league_id,
                as_of=snapshot.run_at,
                model=outlook.model,
                odds=outlook.odds,
            )
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("season odds not kept", extra={"detail": str(failure)})


async def build() -> str:
    """The reference for the bound installation, in whatever state it is in.

    An installation with no league, no credentials, or a state file this build
    cannot open still renders what it does know: raising here would leave the
    turn with nothing at all, and what it is missing is itself orientation.
    """
    installation = None
    try:
        installation = read_installation()
        # Asked for here rather than left to the first request, so an
        # installation holding a league and no cookies still renders the league.
        read_credentials()
        return render(await _assemble(installation))
    except NotConfigured as absent:
        note = SourceNote("ESPN installation", DatasetState.UNAVAILABLE, absent.detail)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        note = SourceNote("installation state", DatasetState.UNAVAILABLE, str(failure))
    return render(
        Snapshot(run_at=datetime.now(UTC), installation=installation, notes=(note,))
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    print(asyncio.run(build()), end="")
