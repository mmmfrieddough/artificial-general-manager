"""The kept runs are what the model said about the league as it stood, which is
also what the agent saw. A run kept twice, or a change of odds or of model
never kept, would misdate when the odds moved and why."""

import resource
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fantasy_engine import SeasonOdds, TeamOdds
from fantasy_state import KeptRun, open_model_runs_store
from fantasy_state.model_runs import MIGRATIONS
from fantasy_state.store import open_database

LEAGUE = {"season": 2026, "league_id": 12345}
MONDAY = datetime(2026, 12, 14, 18, tzinfo=UTC)


def hours(count: float) -> datetime:
    return MONDAY + timedelta(hours=count)


def odds(playoffs: float, *, runs: int = 2_000) -> SeasonOdds:
    return SeasonOdds(
        runs=runs,
        seed=0,
        teams=(TeamOdds(1, playoffs, 0.25, 0.4), TeamOdds(2, 1 - playoffs, 0.0, 0.6)),
    )


def test_a_run_saying_what_the_one_in_force_says_is_not_kept_again(
    tmp_path: Path,
) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")

    assert runs.record(**LEAGUE, as_of=MONDAY, model="a", odds=odds(0.5))
    assert not runs.record(**LEAGUE, as_of=hours(1), model="a", odds=odds(0.5))

    assert runs.at(**LEAGUE, as_of=hours(2)) == KeptRun(MONDAY, "a", odds(0.5))


def test_other_odds_another_run_count_or_another_model_is_kept(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    runs.record(**LEAGUE, as_of=MONDAY, model="a", odds=odds(0.5))

    assert runs.record(**LEAGUE, as_of=hours(1), model="a", odds=odds(0.6))
    assert runs.record(**LEAGUE, as_of=hours(2), model="a", odds=odds(0.6, runs=20_000))
    assert runs.record(**LEAGUE, as_of=hours(3), model="b", odds=odds(0.6, runs=20_000))

    kept = runs.between(**LEAGUE, since=MONDAY, until=hours(3))
    assert [(run.as_of, run.model) for run in kept] == [
        (MONDAY, "a"),
        (hours(1), "a"),
        (hours(2), "a"),
        (hours(3), "b"),
    ]


def test_the_run_in_force_at_a_time_is_the_last_kept_by_then(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    runs.record(**LEAGUE, as_of=MONDAY, model="a", odds=odds(0.5))
    runs.record(**LEAGUE, as_of=hours(2), model="a", odds=odds(0.6))

    assert runs.at(**LEAGUE, as_of=hours(-1)) is None
    assert runs.at(**LEAGUE, as_of=hours(1)) == KeptRun(MONDAY, "a", odds(0.5))
    assert runs.at(**LEAGUE, as_of=hours(2)) == KeptRun(hours(2), "a", odds(0.6))


def test_a_series_starts_with_the_run_in_force_when_it_begins(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    for at, playoffs in ((MONDAY, 0.5), (hours(2), 0.6), (hours(4), 0.7)):
        runs.record(**LEAGUE, as_of=at, model="a", odds=odds(playoffs))

    assert runs.between(**LEAGUE, since=hours(1), until=hours(3)) == (
        KeptRun(MONDAY, "a", odds(0.5)),
        KeptRun(hours(2), "a", odds(0.6)),
    )


def test_each_league_and_season_keeps_runs_of_its_own(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    runs.record(**LEAGUE, as_of=MONDAY, model="a", odds=odds(0.5))

    assert runs.at(season=2026, league_id=54321, as_of=hours(1)) is None
    assert runs.at(season=2027, league_id=12345, as_of=hours(1)) is None
    assert runs.record(
        season=2026, league_id=54321, as_of=MONDAY, model="a", odds=odds(0.5)
    )


def test_a_kept_run_reads_back_exactly_once_the_file_is_reopened(
    tmp_path: Path,
) -> None:
    path = tmp_path / "model-runs.sqlite3"
    exact = SeasonOdds(
        runs=1_999,
        seed=7,
        teams=(
            TeamOdds(1, 1_998 / 1_999, 1 / 1_999, 1 / 3),
            TeamOdds(3, 0.0, 0.0, 0.0),
        ),
    )
    writing = open_model_runs_store(path)
    writing.record(**LEAGUE, as_of=MONDAY, model="a", odds=exact)
    writing.close()

    reading = open_model_runs_store(path, readonly=True)
    assert reading.at(**LEAGUE, as_of=MONDAY) == KeptRun(MONDAY, "a", exact)


def test_a_week_reads_back_by_moment_with_what_its_plays_did(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    week = {**LEAGUE, "period": 16}
    # The second answer about a moment is the closer one.
    for computed, state, chance in ((1, 0, 0.5), (2, 0, 0.52), (3, 3, 0.7)):
        runs.record_week(
            **week,
            state_at=hours(state),
            computed_at=hours(computed),
            model="a",
            runs=1,
            matchups=[
                {"home": 4, "win_chance": chance, "projected": [90, 97 + computed]}
            ],
        )

    def keep(at: int, play: int, found: dict[str, object]) -> None:
        runs.record_plays(**week, at=hours(at), plays=[(9, play, {"found": found})])

    keep(1, 7, {"4": [0.1, True]})
    keep(2, 7, {"4": [0.2, True]})
    keep(3, 7, {})
    keep(3, 8, {})
    runs.record_plays(**week, at=hours(4), plays=[(8, 1, {"found": {}})])

    found = runs.week(**week)
    assert found.chances == (
        (MONDAY.timestamp(), {"4": 0.52}),
        (hours(3).timestamp(), {"4": 0.7}),
    )
    assert found.plays == (
        {"game": 9, "play": 7, "at": hours(1).timestamp(), "found": {"4": [0.2, True]}},
        {"game": 9, "play": 8, "at": hours(3).timestamp(), "found": {}},
        {"game": 8, "play": 1, "at": hours(4).timestamp(), "found": {}},
    )
    assert runs.projected_before(**week, at=hours(3).timestamp()) == {"4": [90, 99]}
    assert runs.projected_before(**week, at=MONDAY.timestamp()) == {}

    other = runs.week(**LEAGUE, period=17)
    assert (other.chances, other.plays) == ((), ())


def test_a_moment_filled_in_later_takes_its_place(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    week = {**LEAGUE, "period": 16}
    for computed, state, chance in ((1, 0, 0.5), (2, 2, 0.7), (8, 1, 0.6), (9, 0, 0.4)):
        runs.record_week(
            **week,
            state_at=hours(state),
            computed_at=hours(computed),
            model="a",
            runs=1,
            matchups=[{"home": 4, "win_chance": chance}],
        )

    assert [chance["4"] for _, chance in runs.week(**week).chances] == [0.4, 0.6, 0.7]


def test_a_long_week_is_read_without_writing_a_file(tmp_path: Path) -> None:
    path = tmp_path / "model-runs.sqlite3"
    writing = open_model_runs_store(path)
    week = {**LEAGUE, "period": 16}
    # Together these are several times what SQLite sorts in memory.
    matchups = [{"home": 4, "win_chance": 0.5, "margins": [0.0] * 5_000}]
    for computed in range(400):
        writing.record_week(
            **week,
            state_at=hours(computed),
            computed_at=hours(computed),
            model="a",
            runs=1,
            matchups=matchups,
        )
    record = {"said": "x" * 10_000}
    writing.record_plays(
        **week, at=MONDAY, plays=[(9, play, record) for play in range(400)]
    )
    reading = open_model_runs_store(path, readonly=True)

    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, limits[1]))
    try:
        found = reading.week(**week)
        reading.projected_before(**week, at=hours(400).timestamp())
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
    assert (len(found.chances), len(found.plays)) == (400, 400)


def test_a_player_has_what_was_last_kept_of_him(tmp_path: Path) -> None:
    runs = open_model_runs_store(tmp_path / "model-runs.sqlite3")
    runs.record_players(**LEAGUE, period=16, expected={7: 11.2, 8: 4.0})
    runs.record_players(**LEAGUE, period=16, expected={7: 12.5})
    assert runs.players(**LEAGUE, period=16) == {7: 12.5, 8: 4.0}
    assert runs.players(**LEAGUE, period=17) == {}


def test_a_file_from_before_a_week_was_kept_has_nothing_of_one(tmp_path: Path) -> None:
    path = tmp_path / "model-runs.sqlite3"
    open_database(path, MIGRATIONS[:1])
    found = open_model_runs_store(path, readonly=True).week(**LEAGUE, period=16)
    assert (found.chances, found.plays) == ((), ())


def test_a_file_from_before_plays_were_kept_still_gives_the_odds(
    tmp_path: Path,
) -> None:
    path = tmp_path / "model-runs.sqlite3"
    open_database(path, MIGRATIONS[:2]).execute(
        "INSERT INTO week_odds VALUES (2026, 12345, 16, 1, 1, 'a', 1, ?)",
        ('[{"home": 4, "win_chance": 0.5}]',),
    )
    found = open_model_runs_store(path, readonly=True).week(**LEAGUE, period=16)
    assert (found.chances, found.plays) == (((1.0, {"4": 0.5}),), ())
