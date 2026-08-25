"""Where this installation keeps what it was given: the league it is bound to,
the credentials for it, and the state its source reads are cached in.

The profile and the credentials are read per call rather than held. The profile
can arrive after the server is already running, and the credential pair is
replaced underneath it.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from espn_fantasy import EspnCredentials, load_credentials

PROFILE_PATH_VARIABLE = "AGM_ESPN_PROFILE"
CREDENTIALS_PATH_VARIABLE = "AGM_ESPN_CREDENTIALS"
STATE_PATH_VARIABLE = "AGM_STATE_DB"


class NotConfigured(Exception):
    """The installation has no confirmed league, or no credentials for it.

    The message leads with the `not_configured` state `espn_get_auth_status`
    reports, so the two name one condition.
    """

    def __init__(self, detail: str) -> None:
        super().__init__(f"not_configured: {detail}")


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


def is_configured() -> bool:
    """Whether both files are there and usable. A file the tools would refuse
    is not an installation, and reporting one as configured leaves the owner
    with nothing to supply."""
    try:
        read_installation()
        read_credentials()
    except NotConfigured:
        return False
    return True
