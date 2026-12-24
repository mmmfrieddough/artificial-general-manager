"""The current fantasy reference: the league as one outer turn finds it.

Assembled and rendered from the recorder's history.
"""

import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from fantasy_engine import SeasonOdds
from fantasy_state import (
    Installation,
    NotConfigured,
    SqliteHistory,
    UnknownSchema,
    open_history,
    open_model_runs,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file

from .assembly import Inactives, Snapshot, SourceNote, assemble
from .render import CLOSING, OPENING, render
from .tape import Tape

SERVICE = "fantasy-reference"

_logger = logging.getLogger(__name__)

__all__ = [
    "CLOSING",
    "OPENING",
    "SERVICE",
    "Inactives",
    "Snapshot",
    "SourceNote",
    "Tape",
    "assemble",
    "build",
    "main",
    "render",
]


def _history() -> SqliteHistory | None:
    """None where the recorder's history cannot be opened, as before its first
    read: the league's settings and standings are then shown as unavailable."""
    try:
        return open_history(readonly=True)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("history unavailable", extra={"detail": str(failure)})
        return None


def _assemble(installation: Installation) -> Snapshot:
    recorded = _history()
    try:
        snapshot = assemble(installation, recorded)
    finally:
        if recorded is not None:
            recorded.close()
    _keep_run(installation, snapshot)
    return snapshot


def _keep_run(installation: Installation, snapshot: Snapshot) -> None:
    """Keep the reference's season odds as what the model said then. A run that
    cannot be kept costs the record that run and the reference nothing."""
    outlook = snapshot.season
    if (
        outlook is None
        or outlook.current is None
        or not isinstance(outlook.current.estimate, SeasonOdds)
    ):
        return
    # Matchups older than the league can be from another week, which makes the
    # odds wrong, and a kept run is never replaced.
    if snapshot.matchups_behind or outlook.preliminary:
        return
    try:
        with closing(open_model_runs()) as runs:
            runs.record(
                season=installation.season,
                league_id=installation.league_id,
                as_of=snapshot.run_at,
                model=outlook.current.model,
                odds=outlook.current.estimate,
            )
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        _logger.warning("season odds not kept", extra={"detail": str(failure)})


def build() -> str:
    """The reference for the bound installation, in whatever state it is in.

    An installation with no league, no credentials, or a state file this build
    cannot open still renders what it does know: raising here would leave the
    turn with nothing at all, and what it is missing is itself orientation.
    """
    installation = None
    try:
        installation = read_installation()
        # Nothing here uses the login, but without one the recorder reads no
        # league, and its absence says why there is none to show.
        read_credentials()
        return render(_assemble(installation))
    except NotConfigured as absent:
        note = SourceNote("ESPN installation", absent.detail)
    except (OSError, UnknownSchema, sqlite3.Error) as failure:
        note = SourceNote("installation state", str(failure))
    return render(
        Snapshot(run_at=datetime.now(UTC), installation=installation, notes=(note,))
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    print(build(), end="")
