"""A configured value read as a permission the installation never gave."""

import pytest
from espn_fantasy_mcp.writes import (
    WRITE_MODE_VARIABLE,
    WriteMode,
    configured_write_mode,
)


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ("disabled", "disabled"),
        ("dry-run", "dry_run"),
        ("enabled", "enabled"),
        ("dry_run", "disabled"),
        ("Enabled", "disabled"),
    ],
)
def test_only_a_named_mode_is_recognized(
    monkeypatch: pytest.MonkeyPatch, configured: str, expected: WriteMode
) -> None:
    monkeypatch.setenv(WRITE_MODE_VARIABLE, configured)

    assert configured_write_mode() == expected


def test_an_undeclared_variable_is_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    assert configured_write_mode() == "disabled"
