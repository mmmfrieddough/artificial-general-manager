"""The freshness check on games built to look absorbed or not, so its verdicts
rest on the evidence and the finish order rather than on a recorded week."""

from datetime import UTC, datetime, timedelta

from fantasy_engine.projection_freshness import (
    Game,
    Kicker,
    Line,
    Verdict,
    kicker_verdicts,
    verdicts,
)

NOW = datetime(2026, 10, 12, 4, tzinfo=UTC)
HOUR = timedelta(hours=1)

PROJECTED = [9.0, 7.0, 5.5, 4.0, 3.0, 1.5]
ACTUAL = [5.0, 10.0, 2.0, 7.0, 1.0, 3.0]
UNRELATED = [0.2, -0.1, -0.3, 0.1, 0.25, -0.15]
"""Small moves that track neither the projection nor the result."""

LATER = Game("later", NOW + HOUR, None, (), ())
"""A game not yet played, which keeps the week from settling."""


def game(
    name: str,
    kickoff: datetime,
    absorbed: bool,
    *,
    end: datetime | None = None,
    snapshot: datetime | None = None,
    kickers: tuple[Kicker, ...] = (),
) -> Game:
    lines = []
    for team in (1, 2):
        for projected, actual, noise in zip(PROJECTED, ACTUAL, UNRELATED):
            then = projected + noise
            coming = (projected + actual) / 2 if absorbed else then
            lines.append(
                Line(team, projected, actual, coming, then if snapshot else None)
            )
    return Game(name, kickoff, end, tuple(lines), tuple(lines), snapshot, kickers)


def test_a_game_over_but_not_yet_absorbed_is_likely_stale() -> None:
    assert verdicts([game("g", NOW - 4 * HOUR, False)], NOW)["g"][0] == "likely stale"


def test_an_absorbed_game_is_likely_fresh_while_the_week_goes_on() -> None:
    found = verdicts([game("g", NOW - 4 * HOUR, True), LATER], NOW)
    assert found["g"][0] == "likely fresh"


def test_every_game_is_settled_once_the_last_one_is_absorbed() -> None:
    silent = Game("early", NOW - 8 * HOUR, None, (), ())
    found = verdicts([silent, game("last", NOW - 4 * HOUR, True)], NOW)
    assert found["early"][0] == found["last"][0] == "settled"


def test_a_game_just_kicked_off_is_stale_and_one_not_started_is_not_played() -> None:
    found = verdicts([game("now", NOW - HOUR, True), LATER], NOW)
    assert found["now"] == ("stale", "in play")
    assert found["later"] == ("not played", "not started")


def test_a_game_long_under_way_is_judged_by_its_evidence() -> None:
    found = verdicts([game("g", NOW - 3 * HOUR, False), LATER], NOW)
    assert found["g"][0] == "likely stale"


def test_a_game_with_no_evidence_is_carried_by_a_later_absorbed_one() -> None:
    silent = Game("silent", NOW - 8 * HOUR, None, (), ())
    found = verdicts([silent, game("late", NOW - 4 * HOUR, True), LATER], NOW)
    assert found["silent"][0] == "likely fresh"
    assert found["late"][0] == "likely fresh"


def test_a_later_game_is_not_absorbed_before_an_earlier_unabsorbed_one() -> None:
    found = verdicts(
        [
            game("early", NOW - 8 * HOUR, False),
            Game("late", NOW - 4 * HOUR, None, (), ()),
        ],
        NOW,
    )
    assert found["early"][0] == "likely stale"
    assert found["late"][0] == "likely stale"


def test_a_snapshot_game_is_judged_by_the_change_since_its_snapshot() -> None:
    end = NOW - 3 * HOUR

    def judged(absorbed: bool) -> tuple[Verdict, str]:
        g = game("g", end - 3 * HOUR, absorbed, end=end, snapshot=end + HOUR / 12)
        return verdicts([g, LATER], NOW)["g"]

    fresh, stale = judged(True), judged(False)
    assert fresh[0] == "likely fresh" and fresh[1].endswith("by snapshot")
    assert stale[0] == "likely stale"


def test_a_snapshot_taken_too_long_after_the_whistle_is_ignored() -> None:
    """Shares that lean toward the result yet have not moved since the
    snapshot: absorbed by the one read, not absorbed by the snapshot."""
    lines = []
    for team in (1, 2):
        for projected, actual in zip(PROJECTED, ACTUAL):
            coming = (projected + actual) / 2
            lines.append(Line(team, projected, actual, coming, coming))
    end = NOW - 3 * HOUR

    def judged(snapshot: datetime) -> tuple[Verdict, str]:
        g = Game("g", end - 3 * HOUR, end, tuple(lines), tuple(lines), snapshot)
        return verdicts([g, LATER], NOW)["g"]

    soon, late = judged(end + HOUR / 12), judged(end + 2 * HOUR)
    assert soon[0] == "likely stale" and soon[1].endswith("by snapshot")
    assert late[0] == "likely fresh" and late[1].endswith("by one read")


def test_a_game_its_own_snapshot_says_was_passed_over_is_unclear() -> None:
    early, late = NOW - 6 * HOUR, NOW - 3 * HOUR
    found = verdicts(
        [
            game("early", early - 3 * HOUR, False, end=early, snapshot=early),
            game("late", late - 3 * HOUR, True, end=late, snapshot=late),
        ],
        NOW,
    )
    assert found["early"][0] == "unclear"
    assert found["late"][0] == "likely fresh"


def test_a_kicker_without_snapshots_is_unclear_until_the_week_settles() -> None:
    first = kicker_verdicts([game("g", NOW - 4 * HOUR, True), LATER], NOW)
    settled = kicker_verdicts([game("g", NOW - 4 * HOUR, True)], NOW)
    assert first["g"][0] == "unclear"
    assert settled["g"][0] == "settled"


def test_a_kicker_is_likely_fresh_once_most_kickers_have_moved() -> None:
    end = NOW - 3 * HOUR

    def kicker(moved: bool) -> Verdict:
        kickers = (Kicker(8.0, 8.4 if moved else 8.0),) * 2
        g = game("g", end - 3 * HOUR, True, end=end, snapshot=end, kickers=kickers)
        return kicker_verdicts([g, LATER], NOW)["g"][0]

    assert kicker(True) == "likely fresh"
    assert kicker(False) == "unclear"
