"""Where this installation keeps what it was given: the league it is bound to,
the credentials for it, and the files its source reads and observations sit in.

The profile and the credentials are read per call rather than held. The profile
can arrive after a process is already running, and the credential pair is
replaced underneath it.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from espn_fantasy import (
    EspnCredentials,
    load_credentials,
    replace_json,
)
from espn_fantasy import install_credentials as write_credentials
from espn_fantasy.transport import CACHE_SOURCE

from .event_checkpoints import SqliteEventCheckpoints, open_event_checkpoints
from .logged_reads import LoggingReadCache
from .observations import open_observations
from .projections import SqliteProjectionObservations, open_projection_observations
from .read_cache import open_read_cache

PROFILE_PATH_VARIABLE = "AGM_ESPN_PROFILE"
CREDENTIALS_PATH_VARIABLE = "AGM_ESPN_CREDENTIALS"
STATE_PATH_VARIABLE = "AGM_STATE_DB"
OBSERVATIONS_PATH_VARIABLE = "AGM_OBSERVATIONS_DB"
PROJECTION_LOG_PATH_VARIABLE = "AGM_PROJECTION_LOG_DB"


class NotConfigured(Exception):
    """The installation has no confirmed league, or no credentials for it."""

    def __init__(self, detail: str) -> None:
        super().__init__(f"not_configured: {detail}")
        self.detail = detail


def _state_path(variable: str, name: str) -> Path:
    configured = os.environ.get(variable)
    if configured:
        return Path(configured)
    # An MCP child's environment is nearly bare: `HOME` arrives, `XDG_STATE_HOME`
    # does not, so the conventional state lookup would resolve somewhere else.
    return Path.home() / ".local" / "state" / "agm" / name


def profile_path() -> Path:
    return _state_path(PROFILE_PATH_VARIABLE, "espn-profile.json")


def credentials_path() -> Path:
    return _state_path(CREDENTIALS_PATH_VARIABLE, "espn-credentials.json")


def state_path() -> Path:
    return _state_path(STATE_PATH_VARIABLE, "state.sqlite3")


def observations_path() -> Path:
    return _state_path(OBSERVATIONS_PATH_VARIABLE, "observations.sqlite3")


def projection_log_path() -> Path:
    return _state_path(PROJECTION_LOG_PATH_VARIABLE, "projection-log.sqlite3")


@dataclass(frozen=True, slots=True)
class Installation:
    season: int
    league_id: int
    team_id: int


def _payload(path: Path, absent: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise NotConfigured(absent) from exc


def read_installation() -> Installation:
    payload = _payload(profile_path(), "this installation has no ESPN league")
    try:
        return Installation(
            season=payload["season"],
            league_id=payload["league_id"],
            team_id=payload["team_id"],
        )
    except (KeyError, TypeError) as exc:
        raise NotConfigured(
            "the ESPN profile names no league, season, or team"
        ) from exc


def read_credentials() -> EspnCredentials:
    try:
        return load_credentials(credentials_path())
    except (OSError, ValueError) as exc:
        raise NotConfigured("this installation has no ESPN credentials") from exc
    except (KeyError, TypeError) as exc:
        raise NotConfigured("the ESPN credentials are missing a cookie") from exc


def install_credentials(credentials: EspnCredentials) -> None:
    write_credentials(credentials_path(), credentials)


def install_profile(installation: Installation) -> None:
    replace_json(
        profile_path(),
        {
            "season": installation.season,
            "league_id": installation.league_id,
            "team_id": installation.team_id,
        },
    )


def open_espn_cache() -> LoggingReadCache:
    """The cache this installation's ESPN reads share, and the record beneath it.

    Every process composes it the same way or they stop sharing documents,
    which is the only thing holding their combined traffic to what the
    transport policy is sized for.
    """
    return LoggingReadCache(
        open_read_cache(state_path(), source=CACHE_SOURCE),
        open_observations(observations_path(), source=CACHE_SOURCE),
    )


def open_projections() -> SqliteProjectionObservations:
    """The record of when each projection value was first seen here."""
    return open_projection_observations(observations_path())


def open_checkpoints() -> SqliteEventCheckpoints:
    """How far each event source has been delivered.

    Beside the projection record rather than in the run's own file, because
    what the owner has already been told about the league does not stop being
    true when a workspace is rebuilt.
    """
    return open_event_checkpoints(observations_path())


def bound_league() -> Installation | None:
    try:
        return read_installation()
    except NotConfigured:
        return None


def is_bound() -> bool:
    return bound_league() is not None
