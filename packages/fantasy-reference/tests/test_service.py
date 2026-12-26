"""A reference left behind by the league tells every turn something false, and
one rendered on every look keeps a small host busy for nothing."""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fantasy_reference import model_service, service
from fantasy_reference.service import Renderer
from fantasy_state import (
    LIVE,
    STATE_DIR_VARIABLE,
    SqliteHistory,
    credentials_path,
    open_history,
    profile_path,
    reference_path,
    runner,
    season_runner,
)


@pytest.fixture
def history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SqliteHistory]:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))
    opened = open_history()
    yield opened
    opened.close()


@pytest.fixture
def builds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each reference built, numbered in turn."""
    made: list[str] = []

    def build() -> str:
        made.append(f"reference {len(made) + 1}\n")
        return made[-1]

    monkeypatch.setattr(service, "build", build)
    return made


def attempt(history: SqliteHistory, source: str = "league") -> None:
    history.record_attempt(source=source, started_at=0, finished_at=0, outcome="failed")


def settle(renderer: Renderer) -> None:
    """Two looks, the second finding nothing new."""
    renderer.check()
    renderer.check()


def test_a_change_in_the_history_is_rendered_and_no_change_is_not(
    history: SqliteHistory, builds: list[str]
) -> None:
    renderer = Renderer()
    settle(renderer)
    settle(renderer)
    assert len(builds) == 1

    attempt(history)
    settle(renderer)
    settle(renderer)

    assert len(builds) == 2
    assert reference_path().read_text() == "reference 2\n"


def test_a_push_from_a_live_game_is_not_rendered(
    history: SqliteHistory, builds: list[str]
) -> None:
    renderer = Renderer()
    settle(renderer)
    attempt(history, LIVE)
    settle(renderer)

    assert len(builds) == 1


def test_a_poll_still_being_kept_is_rendered_once_it_is_done(
    history: SqliteHistory, builds: list[str]
) -> None:
    renderer = Renderer()
    settle(renderer)
    for _ in range(4):
        attempt(history)
        renderer.check()
    assert len(builds) == 1
    renderer.check()

    assert len(builds) == 2


@pytest.mark.usefixtures("history")
def test_installing_a_league_or_a_login_is_rendered(builds: list[str]) -> None:
    renderer = Renderer()
    settle(renderer)
    profile_path().write_text("{}")
    settle(renderer)
    credentials_path().write_text("{}")
    settle(renderer)
    os.utime(credentials_path(), ns=(1, 1))
    settle(renderer)

    assert len(builds) == 4


def test_a_render_that_fails_leaves_no_reference_and_the_service_running(
    history: SqliteHistory, builds: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    renderer = Renderer()
    settle(renderer)

    def broken() -> str:
        raise ValueError("a row this build cannot render")

    with monkeypatch.context() as failing:
        failing.setattr(service, "build", broken)
        attempt(history)
        settle(renderer)
    assert not reference_path().exists()
    attempt(history)
    settle(renderer)

    assert reference_path().read_text() == "reference 2\n"


def test_a_completed_batch_prompts_a_render_without_another_poll(
    history: SqliteHistory, builds: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    revision = 0
    monkeypatch.setattr(season_runner, "revision", lambda: (revision,))
    renderer = Renderer()
    settle(renderer)
    revision += 1
    renderer.check()
    assert len(builds) == 2


def test_a_season_that_cannot_be_prepared_is_tried_again_and_holds_up_nothing(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Stopped(BaseException):
        pass

    done: list[str] = []

    def prepare(*_: object) -> None:
        done.append("prepare")
        if done.count("prepare") == 1:
            raise sqlite3.OperationalError("database is locked")

    def work(*_: object) -> bool:
        done.append("work")
        if done.count("work") == 4:
            raise Stopped
        return True

    attempt(history)
    profile_path().write_text('{"season": 2026, "league_id": 2, "team_id": 1}')
    credentials_path().write_text('{"espn_s2": "x", "swid": "x"}')
    monkeypatch.setattr(model_service, "CHECK_INTERVAL", 0)
    monkeypatch.setattr(model_service, "prepare", prepare)
    monkeypatch.setattr(model_service, "configure", lambda **_: None)
    monkeypatch.setattr(runner, "work", work)
    with pytest.raises(Stopped):
        model_service.main()
    assert done == ["work", "prepare", "work", "prepare", "work", "work"]
