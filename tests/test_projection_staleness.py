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


def game(
    staleness: ModuleType,
    name: str,
    end: float | None,
    absorbed: bool,
    snapshot: float | None = None,
    kickers: tuple[object, ...] = (),
) -> object:
    lines = []
    for team in (1, 2):
        for projected, actual, noise in zip(PROJECTED, ACTUAL, UNRELATED):
            then = projected + noise
            coming = (projected + actual) / 2 if absorbed else then
            lines.append(
                staleness.Line(
                    team, projected, actual, coming, then if snapshot else None
                )
            )
    return staleness.Game(
        name, NOW - 4 * HOUR, end, tuple(lines), tuple(lines), snapshot, kickers
    )


def test_a_game_over_but_not_yet_absorbed_is_likely_stale(
    staleness: ModuleType,
) -> None:
    verdicts = staleness.verdicts([game(staleness, "g", NOW - HOUR, False)], NOW)
    assert verdicts["g"][0] == "likely stale"


def test_an_absorbed_game_is_likely_fresh_while_the_week_goes_on(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    verdicts = staleness.verdicts([game(staleness, "g", NOW - HOUR, True), later], NOW)
    assert verdicts["g"][0] == "likely fresh"


def test_every_game_is_settled_once_the_last_one_is_absorbed(
    staleness: ModuleType,
) -> None:
    silent = staleness.Game("early", NOW - 8 * HOUR, NOW - 5 * HOUR, (), ())
    verdicts = staleness.verdicts(
        [silent, game(staleness, "last", NOW - HOUR, True)], NOW
    )
    assert verdicts["early"][0] == verdicts["last"][0] == "settled"


def test_a_game_in_play_is_stale_and_one_not_started_is_not_played(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    verdicts = staleness.verdicts([game(staleness, "now", None, True), later], NOW)
    assert verdicts["now"] == ("stale", "in play")
    assert verdicts["later"] == ("not played", "not started")


def test_a_game_with_no_evidence_is_carried_by_a_later_absorbed_one(
    staleness: ModuleType,
) -> None:
    silent = staleness.Game("silent", NOW - 8 * HOUR, NOW - 5 * HOUR, (), ())
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    verdicts = staleness.verdicts(
        [silent, game(staleness, "late", NOW - HOUR, True), later], NOW
    )
    assert verdicts["silent"][0] == "likely fresh"
    assert verdicts["late"][0] == "likely fresh"


def test_a_later_game_is_not_absorbed_before_an_earlier_unabsorbed_one(
    staleness: ModuleType,
) -> None:
    verdicts = staleness.verdicts(
        [
            game(staleness, "early", NOW - 5 * HOUR, False),
            staleness.Game("late", NOW - 3 * HOUR, NOW - HOUR, (), ()),
        ],
        NOW,
    )
    assert verdicts["early"][0] == "likely stale"
    assert verdicts["late"][0] == "likely stale"


def test_a_snapshot_game_is_judged_by_the_change_since_its_snapshot(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    end = NOW - 3 * HOUR
    fresh = staleness.verdicts([game(staleness, "g", end, True, end + 300), later], NOW)
    stale = staleness.verdicts(
        [game(staleness, "g", end, False, end + 300), later], NOW
    )
    assert fresh["g"][0] == "likely fresh"
    assert fresh["g"][1].endswith("snapshot")
    assert stale["g"][0] == "likely stale"


def test_a_snapshot_taken_too_long_after_the_whistle_is_ignored(
    staleness: ModuleType,
) -> None:
    """Shares that lean toward the result yet have not moved since the
    snapshot: absorbed by the one read, not absorbed by the snapshot."""
    lines = []
    for team in (1, 2):
        for projected, actual in zip(PROJECTED, ACTUAL):
            coming = (projected + actual) / 2
            lines.append(staleness.Line(team, projected, actual, coming, coming))
    end = NOW - 3 * HOUR
    later = staleness.Game("later", NOW + HOUR, None, (), ())

    def judged(snapshot: float) -> tuple[str, str]:
        g = staleness.Game(
            "g", end - 3 * HOUR, end, tuple(lines), tuple(lines), snapshot
        )
        verdict: tuple[str, str] = staleness.verdicts([g, later], NOW)["g"]
        return verdict

    soon, late = judged(end + 300), judged(end + 2 * HOUR)
    assert soon[0] == "likely stale" and soon[1].endswith("snapshot")
    assert late[0] == "likely fresh" and late[1].endswith("one read")


def test_a_game_its_own_snapshot_says_was_passed_over_is_unclear(
    staleness: ModuleType,
) -> None:
    early, late = NOW - 6 * HOUR, NOW - 3 * HOUR
    verdicts = staleness.verdicts(
        [
            game(staleness, "early", early, False, early + 300),
            game(staleness, "late", late, True, late + 300),
        ],
        NOW,
    )
    assert verdicts["early"][0] == "unclear"
    assert verdicts["late"][0] == "likely fresh"


def test_a_kicker_without_snapshots_is_unclear_until_the_week_settles(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    first = staleness.kicker_verdicts(
        [game(staleness, "g", NOW - HOUR, True), later], NOW
    )
    settled = staleness.kicker_verdicts([game(staleness, "g", NOW - HOUR, True)], NOW)
    assert first["g"][0] == "unclear"
    assert settled["g"][0] == "settled"


def test_a_kicker_is_likely_fresh_once_most_kickers_have_moved(
    staleness: ModuleType,
) -> None:
    later = staleness.Game("later", NOW + HOUR, None, (), ())
    end = NOW - 3 * HOUR

    def kicker(moved: bool) -> tuple[str, str]:
        kickers = (staleness.Kicker(8.0, 8.4 if moved else 8.0),) * 2
        g = game(staleness, "g", end, True, end + 300, kickers)
        verdict: tuple[str, str] = staleness.kicker_verdicts([g, later], NOW)["g"]
        return verdict

    assert kicker(True)[0] == "likely fresh"
    assert kicker(False)[0] == "unclear"
