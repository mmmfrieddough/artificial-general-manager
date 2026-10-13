"""The staleness check on games built to look absorbed or not, so its verdicts
rest on the evidence and the finish order rather than on a recorded week."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

STALENESS = (
    Path(__file__).parent.parent / "tools" / "projection-recorder" / "staleness.py"
)
NOW = 1_000_000.0
HOUR = 3600.0

PROJECTED = [9.0, 7.0, 5.5, 4.0, 3.0, 1.5]
ACTUAL = [5.0, 10.0, 2.0, 7.0, 1.0, 3.0]
UNRELATED = [0.2, -0.1, -0.3, 0.1, 0.25, -0.15]
"""Small moves that track neither the projection nor the result."""


@pytest.fixture(scope="module")
def staleness() -> ModuleType:
    spec = importlib.util.spec_from_file_location("staleness", STALENESS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def game(staleness: ModuleType, name: str, end: float | None, absorbed: bool) -> object:
    lines = []
    for team in (1, 2):
        for projected, actual, noise in zip(PROJECTED, ACTUAL, UNRELATED):
            coming = (projected + actual) / 2 if absorbed else projected + noise
            lines.append(staleness.Line(team, projected, actual, coming))
    return staleness.Game(name, NOW - 4 * HOUR, end, tuple(lines))


def test_a_game_not_yet_absorbed_is_stale(staleness: ModuleType) -> None:
    verdicts = staleness.verdicts([game(staleness, "g", NOW - HOUR, False)], NOW)
    assert verdicts["g"][0] == "stale"


def test_an_absorbed_game_is_fresh(staleness: ModuleType) -> None:
    verdicts = staleness.verdicts([game(staleness, "g", NOW - HOUR, True)], NOW)
    assert verdicts["g"][0] == "fresh"


def test_a_game_in_play_is_stale_and_one_not_started_is_fresh(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, ())
    verdicts = staleness.verdicts([game(staleness, "now", None, True), later], NOW)
    assert verdicts["now"] == ("stale", "in play")
    assert verdicts["later"] == ("fresh", "not started")


def test_a_game_with_no_evidence_is_carried_by_a_later_absorbed_one(
    staleness: ModuleType,
) -> None:
    silent = staleness.Game("silent", NOW - 8 * HOUR, NOW - 5 * HOUR, ())
    verdicts = staleness.verdicts(
        [silent, game(staleness, "late", NOW - HOUR, True)], NOW
    )
    assert verdicts["silent"][0] == "fresh"
    assert verdicts["late"][0] == "fresh"


def test_a_later_game_is_not_absorbed_before_an_earlier_unabsorbed_one(
    staleness: ModuleType,
) -> None:
    verdicts = staleness.verdicts(
        [
            game(staleness, "early", NOW - 5 * HOUR, False),
            staleness.Game("late", NOW - 3 * HOUR, NOW - HOUR, ()),
        ],
        NOW,
    )
    assert verdicts["early"][0] == "stale"
    assert verdicts["late"][0] == "stale"
