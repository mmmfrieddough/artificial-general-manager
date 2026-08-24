"""Connection-status failures the agent would act on without announcing them."""

import json
from pathlib import Path

import anyio
import pytest
from espn_fantasy_mcp import build_server
from espn_fantasy_mcp.installation import (
    CREDENTIALS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
)
from mcp.types import CallToolResult

PROFILE = {"season": 2026, "league_id": 9998887, "team_id": 4}
CREDENTIALS = {"swid": "{SWID}", "espn_s2": "SYNTHETIC"}


def read_status() -> object:
    result = anyio.run(build_server().call_tool, "espn_get_auth_status", {})
    assert isinstance(result, CallToolResult)
    return result.structured_content["status"]


def install(
    directory: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    profile: object = PROFILE,
    credentials: object = CREDENTIALS,
) -> None:
    """Write whichever halves are given, and point the adapter at both."""
    for variable, name, body in (
        (PROFILE_PATH_VARIABLE, "espn-profile.json", profile),
        (CREDENTIALS_PATH_VARIABLE, "espn-credentials.json", credentials),
    ):
        path = directory / name
        if body is not None:
            path.write_text(json.dumps(body))
        monkeypatch.setenv(variable, str(path))


def test_an_absent_profile_is_not_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch, profile=None)

    assert read_status() == "not_configured"


def test_a_league_with_no_credentials_is_not_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch, credentials=None)

    assert read_status() == "not_configured"


def test_a_profile_naming_no_league_is_not_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch, profile={})

    assert read_status() == "not_configured"


def test_both_supplied_is_unknown_until_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)

    assert read_status() == "unknown"


def test_the_default_locations_are_under_the_home_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An MCP child inherits `HOME` but not `AGM_ESPN_PROFILE` unless the server
    # declares it, so this is the environment the defaults are reached from.
    state = tmp_path / ".local" / "state" / "agm"
    state.mkdir(parents=True)
    install(state, monkeypatch)
    monkeypatch.delenv(PROFILE_PATH_VARIABLE)
    monkeypatch.delenv(CREDENTIALS_PATH_VARIABLE)
    monkeypatch.setenv("HOME", str(tmp_path))

    assert read_status() == "unknown"
