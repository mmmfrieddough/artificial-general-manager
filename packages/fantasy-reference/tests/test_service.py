"""A reference left behind by the league tells every turn something false, and
one rendered on every look keeps a small host busy for nothing."""

import os
from pathlib import Path

import pytest
from fantasy_reference import service
from fantasy_reference.service import RENDER_INTERVAL, Renderer
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    HISTORY_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    SqliteHistory,
    open_history,
)


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(HISTORY_PATH_VARIABLE, str(tmp_path / "history.sqlite3"))
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "profile.json"))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(tmp_path / "credentials.json"))
    return tmp_path


@pytest.fixture
def builds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each reference built, numbered in turn."""
    made: list[str] = []

    def build() -> str:
        made.append(f"reference {len(made) + 1}\n")
        return made[-1]

    monkeypatch.setattr(service, "build", build)
    return made


def attempt(history: SqliteHistory, at: float) -> None:
    history.record_attempt(
        source="league", started_at=at, finished_at=at, outcome="failed"
    )


def settle(renderer: Renderer, now: float) -> None:
    """Two looks a second apart, the second finding nothing new."""
    renderer.check(now)
    renderer.check(now + 1)


def test_a_change_in_the_history_is_rendered_and_no_change_is_not(
    installed: Path, builds: list[str]
) -> None:
    path = installed / "reference.txt"
    renderer = Renderer(path)
    settle(renderer, 0)
    settle(renderer, 2)
    assert len(builds) == 1

    history = open_history()
    attempt(history, 0)
    settle(renderer, 4)
    settle(renderer, 6)
    attempt(history, 1)
    settle(renderer, 8)
    history.close()

    assert len(builds) == 3
    assert path.read_text() == "reference 3\n"


def test_a_poll_still_being_kept_is_rendered_once_it_is_done(
    installed: Path, builds: list[str]
) -> None:
    renderer = Renderer(installed / "reference.txt")
    settle(renderer, 0)
    history = open_history()
    for second in range(2, 6):
        attempt(history, second)
        renderer.check(second)
    assert len(builds) == 1
    renderer.check(6)
    history.close()

    assert len(builds) == 2


def test_installing_a_league_or_a_login_is_rendered(
    installed: Path, builds: list[str]
) -> None:
    renderer = Renderer(installed / "reference.txt")
    settle(renderer, 0)
    (installed / "profile.json").write_text("{}")
    settle(renderer, 2)
    login = installed / "credentials.json"
    login.write_text("{}")
    settle(renderer, 4)
    os.utime(login, ns=(1, 1))
    settle(renderer, 6)

    assert len(builds) == 4


def test_an_unchanged_league_is_rendered_again_once_the_last_is_old(
    installed: Path, builds: list[str]
) -> None:
    renderer = Renderer(installed / "reference.txt")
    settle(renderer, 0)
    renderer.check(RENDER_INTERVAL)
    assert len(builds) == 1
    renderer.check(RENDER_INTERVAL + 1)

    assert len(builds) == 2


def test_a_render_that_fails_leaves_no_reference_and_the_service_running(
    installed: Path, builds: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = installed / "reference.txt"
    renderer = Renderer(path)
    settle(renderer, 0)

    def broken() -> str:
        raise ValueError("a row this build cannot render")

    with monkeypatch.context() as failing:
        failing.setattr(service, "build", broken)
        settle(renderer, RENDER_INTERVAL)
    assert not path.exists()
    settle(renderer, 2 * RENDER_INTERVAL)

    assert path.read_text() == "reference 2\n"
