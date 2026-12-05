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
    ConnectionCheck,
    EspnCredentials,
    check_connection,
    load_credentials,
    read_fan_leagues,
    replace_json,
)
from espn_fantasy import install_credentials as write_credentials
from espn_fantasy.transport import CACHE_SOURCE, EspnHttpClient

from .activity_topics import SqliteActivityTopics, open_activity_topic_store
from .event_checkpoints import SqliteEventCheckpoints, open_event_checkpoints
from .logged_reads import LoggingReadCache
from .observations import open_observations
from .projection_history import SqliteProjectionHistory, open_projection_history_store
from .projections import SqliteProjectionObservations, open_projection_observations
from .read_cache import open_read_cache
from .snapshots import SqliteProjectionSnapshots, open_projection_snapshots

STATE_DIR_VARIABLE = "AGM_STATE_DIR"
PROFILE_PATH_VARIABLE = "AGM_ESPN_PROFILE"
CREDENTIALS_PATH_VARIABLE = "AGM_ESPN_CREDENTIALS"
STATE_PATH_VARIABLE = "AGM_STATE_DB"
OBSERVATIONS_PATH_VARIABLE = "AGM_OBSERVATIONS_DB"
PROJECTION_HISTORY_PATH_VARIABLE = "AGM_PROJECTION_HISTORY_DB"


class NotConfigured(Exception):
    """The installation has no confirmed league, or no credentials for it."""

    def __init__(self, detail: str) -> None:
        super().__init__(f"not_configured: {detail}")
        self.detail = detail


def state_dir() -> Path:
    configured = os.environ.get(STATE_DIR_VARIABLE)
    if configured:
        return Path(configured)
    # An MCP child's environment is nearly bare: `HOME` arrives, `XDG_STATE_HOME`
    # does not, so the conventional state lookup would resolve somewhere else.
    return Path.home() / ".local" / "state" / "agm"


def _state_path(variable: str, name: str) -> Path:
    configured = os.environ.get(variable)
    return Path(configured) if configured else state_dir() / name


def profile_path() -> Path:
    return _state_path(PROFILE_PATH_VARIABLE, "espn-profile.json")


def credentials_path() -> Path:
    return _state_path(CREDENTIALS_PATH_VARIABLE, "espn-credentials.json")


def state_path() -> Path:
    return _state_path(STATE_PATH_VARIABLE, "state.sqlite3")


def observations_path() -> Path:
    return _state_path(OBSERVATIONS_PATH_VARIABLE, "observations.sqlite3")


def projection_history_path() -> Path:
    return _state_path(PROJECTION_HISTORY_PATH_VARIABLE, "projection-history.sqlite3")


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


async def bind_league(
    http: EspnHttpClient, *, swid: str, league_id: int
) -> ConnectionCheck:
    """Bind this installation to a league the `SWID` holds a team in, where ESPN
    opens it with the pair `http` carries."""
    leagues = [
        league
        for league in await read_fan_leagues(http, swid=swid)
        if league.league_id == league_id
    ]
    if not leagues:
        return ConnectionCheck(
            health="invalid",
            identity=None,
            detail="these credentials hold no team in that league",
        )
    # A league id outlives a season and the profile lists an entry per season it
    # was played, so the newest is the one being asked for.
    wanted = max(leagues, key=lambda league: league.season)
    checked = await check_connection(
        http, season=wanted.season, league_id=league_id, swid=swid
    )
    if checked.identity is not None:
        install_profile(
            Installation(
                season=checked.identity.season,
                league_id=checked.identity.league_id,
                team_id=checked.identity.team_id,
            )
        )
    return checked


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


def open_activity_topics(team_id: int) -> SqliteActivityTopics:
    """The activity feed's topics this installation has already read as
    `team_id`."""
    return open_activity_topic_store(state_path(), team_id=team_id)


def open_projections() -> SqliteProjectionObservations:
    """The record of when each projection value was first seen here."""
    return open_projection_observations(observations_path())


def open_projection_history(*, readonly: bool = False) -> SqliteProjectionHistory:
    """Every change to a player's projections the recorder has seen. A file of
    its own, since it grows all season and a cap on it would lose the record it
    exists to keep."""
    return open_projection_history_store(projection_history_path(), readonly=readonly)


def open_snapshots() -> SqliteProjectionSnapshots:
    """Each game's projected roles at its final whistle, which the events
    service takes and the freshness check reads."""
    return open_projection_snapshots(observations_path())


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
