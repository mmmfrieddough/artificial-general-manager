"""Connection-status failures the agent would act on without announcing them."""

from pathlib import Path

import anyio
import pytest
from espn_fantasy_mcp import PROFILE_PATH_VARIABLE, build_server
from mcp.types import CallToolResult


def read_status() -> object:
    result = anyio.run(build_server().call_tool, "espn_get_auth_status", {})
    assert isinstance(result, CallToolResult)
    return result.structured_content["status"]


def test_absent_profile_is_not_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "espn-profile.json"))

    assert read_status() == "not_configured"


def test_present_profile_is_unknown_until_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text("{}\n")
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))

    assert read_status() == "unknown"


def test_default_location_is_under_the_home_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An MCP child inherits `HOME` but not `AGM_ESPN_PROFILE` unless the server
    # declares it, so this is the environment the default is reached from.
    monkeypatch.delenv(PROFILE_PATH_VARIABLE, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    profile = tmp_path / ".local" / "state" / "agm" / "espn-profile.json"
    profile.parent.mkdir(parents=True)
    profile.write_text("{}\n")

    assert read_status() == "unknown"
