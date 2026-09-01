"""The service failing in a way that stops it recording at all."""

from pathlib import Path

import pytest
from fantasy_events import serve
from fantasy_state import (
    OBSERVATIONS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    STATE_PATH_VARIABLE,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_a_deployment_with_no_league_yet_waits_instead_of_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The host installs this service before the owner has connected anything.
    # A run that exits there is restarted until systemd gives up on the unit,
    # and the first weeks of the season pass unrecorded.
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "absent.json"))
    monkeypatch.setenv(
        OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "observations.sqlite3")
    )
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))

    await serve(once=True)
