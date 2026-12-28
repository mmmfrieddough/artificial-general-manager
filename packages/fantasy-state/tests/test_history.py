"""A history that keeps a change twice, misses one, or loses an attempt reads
exactly like a right one, and nothing would notice until it was queried."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fantasy_engine.projection_steps import Change
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    INACTIVES,
    INJURY_LISTINGS,
    INJURY_REPORT,
    LEAGUE,
    NFL_TRANSACTIONS,
    PLAYS,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    TEMPLATE,
    WEEK,
    Attempt,
    Fact,
    Listing,
    PlayerChange,
    PlayerDetails,
    ProjectionChange,
    Run,
    SimulationChange,
    SourceState,
    SqliteHistory,
    WeeklyChange,
    WeeklyLine,
    nfl_players_at,
    open_history_store,
)
from fantasy_state.history import MIGRATIONS, Outcome
from fantasy_state.store import UnknownSchema, open_database


def week(player: int, n: int, stats: str | None) -> Fact:
    return Fact("projections", (2026, player, WEEK, n), (stats,))


def details(
    player: int,
    status: str | None,
    team: int = 3,
    season: int = 2026,
    droppable: bool | None = None,
) -> Fact:
    return Fact(
        "players",
        (season, player),
        ("Name", team, 2, "[2,23]", status, None, droppable),
    )


def read(log: SqliteHistory, at: float, *facts: Fact) -> int:
    return log.record_attempt(
        source=TEMPLATE,
        started_at=at - 0.5,
        finished_at=at,
        outcome="read",
        season=2026,
        scope={"scoring_period": 4},
        entries=len(facts),
        facts=facts,
    )


def rows(path: Path, sql: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(sql).fetchall()


def test_keeps_a_row_only_for_a_first_value_and_each_change(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    log = open_history_store(path)
    assert read(log, 1.0, week(10, 4, '{"53":5}'), week(11, 4, None)) == 2
    assert read(log, 2.0, week(10, 4, '{"53":5}'), week(11, 4, None)) == 0
    assert read(log, 3.0, week(10, 4, '{"53":6}'), week(11, 4, '{"53":1}')) == 2
    assert read(log, 4.0, week(10, 4, None), week(11, 4, '{"53":1}')) == 1
    assert read(log, 4.0, details(10, "ACTIVE"), details(11, None)) == 2
    assert read(log, 5.0, details(10, "ACTIVE", team=4), details(11, None)) == 1
    # Another season is a key of its own.
    assert read(log, 6.0, details(10, "ACTIVE", team=4, season=2027)) == 1
    log.close()

    assert rows(path, "SELECT attempt_id, player_id, stats FROM projections") == [
        (1, 10, '{"53":5}'),
        (1, 11, None),
        (3, 10, '{"53":6}'),
        (3, 11, '{"53":1}'),
        (4, 10, None),
    ]
    assert rows(
        path, "SELECT attempt_id, season, player_id, pro_team_id FROM players"
    ) == [
        (5, 2026, 10, 3),
        (5, 2026, 11, 3),
        (6, 2026, 10, 4),
        (7, 2027, 10, 4),
    ]


def test_every_attempt_is_kept_whatever_came_of_it(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    log = open_history_store(path)
    read(log, 1.0, week(10, 4, '{"53":5}'))
    log.record_attempt(
        source=TEMPLATE,
        started_at=2.0,
        finished_at=2.1,
        outcome="failed",
        failure="transport",
    )
    log.close()

    assert rows(
        path,
        "SELECT id, source, outcome, failure, season, scope, entries, changed"
        " FROM attempts",
    ) == [
        (1, TEMPLATE, "read", None, 2026, '{"scoring_period": 4}', 1, 1),
        (2, TEMPLATE, "failed", "transport", None, None, None, 0),
    ]


def test_a_restart_compares_against_what_was_kept(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    first = open_history_store(path)
    read(first, 1.0, week(10, 4, '{"53":5}'), details(10, "OUT"))
    first.close()

    second = open_history_store(path)
    assert read(second, 2.0, week(10, 4, '{"53":5}'), details(10, "OUT")) == 0
    second.close()


def test_a_key_a_whole_read_no_longer_lists_is_kept_as_removed(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.sqlite3"
    log = open_history_store(path)

    def plays(at: float, *listed: tuple[int, dict[int, str]]) -> None:
        log.record_attempt(
            source=PLAYS,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            facts=[
                Fact("plays", (2026, game, play), (text, None))
                for game, played in listed
                for play, text in played.items()
            ],
            listed=[
                Listing(
                    "plays", (2026, game), frozenset((2026, game, p) for p in played)
                )
                for game, played in listed
            ],
        )

    plays(1.0, (501, {1: "catch", 2: "run"}), (502, {1: "sack"}))
    # Game 502 is not read, so nothing of it is taken out.
    plays(2.0, (501, {1: "catch"}))
    plays(3.0, (501, {1: "catch"}))

    assert rows(path, "SELECT attempt_id, game_id, play_id, play FROM plays") == [
        (1, 501, 1, "catch"),
        (1, 501, 2, "run"),
        (1, 502, 1, "sack"),
        (2, 501, 2, None),
    ]


def test_reads_each_players_changes_in_the_order_they_came(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(
        log,
        1.0,
        week(10, 4, '{"42":65,"53":6}'),
        Fact("projections", (2026, 10, SEASON, None), ('{"53":75}',)),
        week(11, 4, '{"53":4}'),
        details(10, None),
    )
    read(log, 2.0, week(10, 4, None), details(10, "OUT"))
    log.record_attempt(
        source=TEMPLATE,
        started_at=0.4,
        finished_at=0.5,
        outcome="read",
        season=2025,
        facts=[
            Fact("projections", (2025, 10, REST_OF_SEASON, None), ('{"53":3}',)),
            details(10, "OUT", season=2025),
        ],
    )

    assert log.projection_changes(season=2026, player_ids=[10]) == (
        ProjectionChange(10, WEEK, 4, 1, 1.0, {42: 65, 53: 6}),
        ProjectionChange(10, SEASON, None, 1, 1.0, {53: 75}),
        ProjectionChange(10, WEEK, 4, 2, 2.0, None),
    )
    assert log.player_changes(season=2026, player_ids=[10]) == (
        PlayerChange(10, 1, 1.0, 2, None),
        PlayerChange(10, 2, 2.0, 2, "OUT"),
    )
    assert log.read_between(source=TEMPLATE, season=2026) == (1.0, 2.0)
    assert log.read_between(source=TEMPLATE, season=2024) is None
    assert log.read_between(source="other", season=2026) is None
    log.record_attempt(
        source=TEMPLATE, started_at=500, finished_at=500, outcome="failed"
    )
    read(log, 900.0, week(10, 4, None))
    assert log.gaps(source=TEMPLATE, season=2026, longer_than=600.0) == ((2.0, 900.0),)
    assert log.gaps(source=TEMPLATE, season=2026, longer_than=1000.0) == ()


def test_a_player_rebuilt_from_the_history_keeps_espn_s_undroppable_flag(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    at = read(
        log,
        1.0,
        details(10, None, droppable=False),
        details(11, None),
        details(12, None, droppable=True),
    )

    players = nfl_players_at(log, season=2026, week=4, at=at)

    # A player kept before the flag was recorded is droppable, as nearly all are.
    assert {p: player.droppable for p, player in players.items()} == {
        10: False,
        11: True,
        12: True,
    }


def test_reads_players_as_they_stood_and_their_changes_since(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(log, 1.0, details(10, None), details(11, "OUT", droppable=False))
    read(log, 2.0, details(10, "QUESTIONABLE", team=4))
    read(log, 3.0, details(10, "OUT", team=4), details(12, None))

    assert log.players_at(season=2026, player_ids=[10, 11, 12], at=2) == {
        10: PlayerDetails("Name", 4, 2, "QUESTIONABLE", (2, 23), None),
        11: PlayerDetails("Name", 3, 2, "OUT", (2, 23), False),
    }
    assert log.player_changes(season=2026, player_ids=[10, 12], after=1, until=2) == (
        PlayerChange(10, 2, 2.0, 2, "QUESTIONABLE"),
    )
    assert log.player_changes(season=2026, player_ids=[10, 12], after=2) == (
        PlayerChange(10, 3, 3.0, 2, "OUT"),
        PlayerChange(12, 3, 3.0, 2, None),
    )


def league(log: SqliteHistory, at: float, kind: str, records: dict[Any, Any]) -> int:
    return log.record_attempt(
        source=LEAGUE,
        started_at=at - 0.5,
        finished_at=at,
        outcome="read",
        season=2026,
        scope={"league_id": 7},
        facts=[
            Fact("league_state", (2026, 7, kind, key), (json.dumps(record),))
            for key, record in records.items()
        ],
        listed=[
            Listing(
                "league_state",
                (2026, 7, kind),
                frozenset((2026, 7, kind, key) for key in records),
            )
        ],
    )


def test_reads_the_league_as_it_stood_and_what_was_first_kept_since(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    league(log, 1.0, "pending", {"a": {"tally": 1}, "b": {"tally": 1}})
    league(log, 2.0, "pending", {"a": {"tally": 2}})
    league(log, 3.0, "pending", {"a": {"tally": 2}, "c": {"tally": 1}})

    def pending(at: int) -> dict[Any, Any]:
        return log.league_state(season=2026, league_id=7, kind="pending", at=at)

    assert pending(1) == {"a": {"tally": 1}, "b": {"tally": 1}}
    # Taken out of a whole read, so no longer standing.
    assert pending(2) == {"a": {"tally": 2}}
    assert pending(3) == {"a": {"tally": 2}, "c": {"tally": 1}}
    assert log.league_state(season=2026, league_id=8, kind="pending", at=3) == {}
    # A record kept again because it changed is not one kept for the first time.
    assert log.league_state_added(
        season=2026, league_id=7, kind="pending", after=1, until=3
    ) == ({"tally": 1},)


def test_reads_the_weeks_filed_for_and_each_filing_as_it_stood(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def filed(at: float, club: str, filing: dict[str, list[str]] | None) -> None:
        log.record_attempt(
            source=INJURY_REPORT,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=[
                Fact(
                    "injury_reports",
                    (2026, 15, club),
                    (None if filing is None else json.dumps(filing),),
                )
            ],
        )

    row = ["Name", "WR", "Knee", "Limited Participation in Practice", ""]
    filed(1.0, "DAL", None)
    filed(2.0, "DAL", {"name": row})
    filed(3.0, "KC", {"name": row})

    assert log.filings_kept(season=2026, after=1, until=3) == {15: 3.0}
    assert log.filings_kept(season=2026, after=3, until=3) == {}
    assert log.filings_at(season=2026, week=15, at=1) == {"DAL": None}
    assert log.filings_at(season=2026, week=15, at=3) == {
        "DAL": {"name": row},
        "KC": {"name": row},
    }
    filed(4.0, "DAL", {"name": [*row[:4], "Questionable"]})
    # A heading with no table is not a filing.
    assert log.filing_times(season=2026, week=15, at=99) == {
        "DAL": (2.0, 4.0),
        "KC": (3.0, 3.0),
    }
    assert log.filing_times(season=2026, week=15, at=2) == {"DAL": (2.0, 2.0)}


def test_reads_a_player_s_injury_listing_as_it_stood(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def listed(at: float, player_id: int, entry: dict[str, str] | None) -> None:
        listing = None if entry is None else json.dumps(entry)
        log.record_attempt(
            source=INJURY_LISTINGS,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=[Fact("injury_listings", (2026, player_id), (listing,))],
        )

    listed(1.0, 1, {"injury": "Knee"})
    listed(2.0, 2, {"injury": "Hip"})
    listed(3.0, 1, {"injury": "Hamstring"})
    listed(4.0, 1, None)

    def at(attempt: int) -> dict[int, dict[str, Any]]:
        return log.injury_listings_at(season=2026, player_ids=[1], at=attempt)

    assert at(2) == {1: {"injury": "Knee"}}
    assert at(3) == {1: {"injury": "Hamstring"}}
    assert at(4) == {}
    assert log.injury_listings_at(season=2026, player_ids=[], at=4) == {}


def test_reads_each_version_of_a_club_s_inactive_list(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def listed(at: float, club: str, players: list[list[str]]) -> None:
        log.record_attempt(
            source=INACTIVES,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=[Fact("inactives", (2026, 15, club), (json.dumps(players),))],
        )

    listed(1.0, "DAL", [["Name", "WR"]])
    listed(2.0, "DAL", [["Name", "WR"], ["Other", "RB"]])

    assert log.inactive_lists(season=2026, week=15, at=1) == {"DAL": [[["Name", "WR"]]]}
    assert log.inactive_lists(season=2026, week=15, at=2) == {
        "DAL": [[["Name", "WR"]], [["Name", "WR"], ["Other", "RB"]]]
    }
    assert log.inactive_lists(season=2026, week=14, at=2) == {}


def test_reads_the_transactions_filed_since_a_day_as_they_stood(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def filed(at: float, *entries: tuple[str, int, str | None]) -> None:
        log.record_attempt(
            source=NFL_TRANSACTIONS,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=[
                Fact("nfl_transactions", (2026, day, club), (said and "DAL", said))
                for day, club, said in entries
            ],
        )

    filed(1.0, ("2026-12-13", 6, "Old."), ("2026-12-14", 6, "One."))
    filed(2.0, ("2026-12-14", 6, "One. Two."), ("2026-12-14", 3, "Three."))
    filed(3.0, ("2026-12-14", 3, None), ("2026-12-15", 9, "Four."))

    def standing(at: int) -> list[tuple[str, int, str, str]]:
        return log.nfl_transactions_at(season=2026, since="2026-12-14", at=at)

    assert standing(1) == [("2026-12-14", 6, "DAL", "One.")]
    assert standing(2) == [
        ("2026-12-14", 3, "DAL", "Three."),
        ("2026-12-14", 6, "DAL", "One. Two."),
    ]
    assert standing(3) == [
        ("2026-12-15", 9, "DAL", "Four."),
        ("2026-12-14", 6, "DAL", "One. Two."),
    ]


def test_reads_a_source_s_attempts_and_the_one_standing_at_any(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    log.record_attempt(
        source=LEAGUE,
        started_at=0.5,
        finished_at=1.0,
        outcome="failed",
        failure="refused",
    )
    read(log, 2.0)
    league(log, 3.0, "settings", {0: {}})

    assert log.latest_attempt() == Attempt(3, 3.0, "read", None, {"league_id": 7})
    by_then = log.latest_attempt(by=2.5)
    assert by_then is not None and by_then.attempt_id == 2
    assert log.latest_attempt(by=0.5) is None
    assert log.attempt(1) == Attempt(1, 1.0, "failed", "refused", None)
    assert log.attempt(4) is None
    assert log.last_attempt(source=LEAGUE, at=2) == Attempt(
        1, 1.0, "failed", "refused", None
    )
    assert log.last_kept(source=LEAGUE, season=2026, at=1) is None
    assert log.last_kept(source=LEAGUE, season=2026, at=3) == Attempt(
        3, 3.0, "read", None, {"league_id": 7}
    )
    # A read with a part that failed still kept the rest.
    log.record_attempt(
        source=LEAGUE,
        started_at=4.5,
        finished_at=5.0,
        outcome="failed",
        failure="refused",
        season=2026,
        scope={"league_id": 7, "failed": {"waivers": "refused"}},
    )
    assert log.last_kept(source=LEAGUE, season=2026, at=4) == Attempt(
        4, 5.0, "failed", "refused", {"league_id": 7, "failed": {"waivers": "refused"}}
    )
    unfailed = log.last_kept(source=LEAGUE, season=2026, at=4, part="waivers")
    assert unfailed is not None and unfailed.attempt_id == 3
    failing = log.last_kept(source=LEAGUE, season=2026, at=4, part="rosters")
    assert failing is not None and failing.attempt_id == 4
    assert log.last_kept(source=LEAGUE, season=2027, at=4) is None
    assert log.attempts(source=LEAGUE, after=1, until=3) == (
        Attempt(3, 3.0, "read", None, {"league_id": 7}),
    )
    assert open_history_store(tmp_path / "empty.sqlite3").latest_attempt() is None


def test_reads_each_club_s_abbreviation_this_season(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(log, 1.0, Fact("pro_teams", (2026, 6), ("Dal",)))
    read(log, 2.0, Fact("pro_teams", (2026, 6), ("DAL",)))
    read(log, 3.0, Fact("pro_teams", (2025, 6), ("Old",)))

    assert log.pro_teams(season=2026) == {6: "DAL"}


def test_reads_these_players_changes_for_these_weeks(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(
        log,
        1.0,
        week(10, 4, '{"53":6}'),
        week(10, 5, '{"53":5}'),
        week(11, 4, '{"53":3}'),
    )
    read(log, 2.0, week(11, 4, None), week(10, 4, '{"53":7}'))

    assert log.weekly_changes(season=2026, player_ids=[11, 10], weeks=[4]) == (
        WeeklyChange(10, 4, 1.0, {53: 6}),
        WeeklyChange(10, 4, 2.0, {53: 7}),
        WeeklyChange(11, 4, 1.0, {53: 3}),
        WeeklyChange(11, 4, 2.0, None),
    )


def test_reads_the_weekly_lines_standing_at_a_moment(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    read(
        log,
        1.0,
        week(10, 4, '{"53":6}'),
        week(10, 5, '{"53":5}'),
        week(11, 4, '{"53":4}'),
        week(12, 3, '{"53":1}'),
        details(10, None, team=3),
    )
    read(
        log, 2.0, week(10, 4, '{"53":7}'), week(11, 4, None), details(10, None, team=8)
    )
    read(log, 3.0, week(10, 4, '{"53":8}'))

    # Each line with the club as of the read that saw it; a withdrawn line and
    # the weeks outside the ones named are left out.
    assert log.weekly_lines(season=2026, at=2.0, weeks=range(4, 6)) == {
        (10, 4): WeeklyLine({53: 7}, 2.0, 8),
        (10, 5): WeeklyLine({53: 5}, 1.0, 3),
    }
    assert log.weekly_lines(season=2026, at=2.0, weeks=range(3, 4)) == {
        (12, 3): WeeklyLine({53: 1}, 1.0, None),
    }
    assert log.weekly_rewrites(season=2026, since=1.5, until=3.0) == (
        Change(10, 4, 2.0),
        Change(11, 4, 2.0),
        Change(10, 4, 3.0),
    )
    assert log.weekly_rewrites(season=2026, since=0.0, until=1.0) == ()


def test_keeps_each_run_of_a_teams_simulation_once(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def simulated(league: int, team: int, run: Run, at: float, title: float) -> Fact:
        return Fact(
            "simulations", (2026, league, team, run), (at, f'{{"championPct":{title}}}')
        )

    def reading(at: float, *facts: Fact) -> int:
        return log.record_attempt(
            source=SIMULATION,
            started_at=at,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=facts,
        )

    first = (
        simulated(7, 1, CURRENT, 100.0, 0.3),
        simulated(7, 1, DRAFT_DAY, 10.0, 0.1),
        simulated(7, 2, CURRENT, 100.0, 0.7),
    )
    assert reading(1.0, *first) == 3
    assert reading(2.0, *first) == 0
    # A new run is kept even where a team's results repeat the last.
    again = simulated(7, 1, CURRENT, 200.0, 0.3)
    assert reading(3.0, again, simulated(7, 1, DRAFT_DAY, 10.0, 0.1)) == 1
    # Another league's team of the same id is a key of its own.
    assert reading(4.0, simulated(8, 1, CURRENT, 200.0, 0.5)) == 1

    assert log.simulation_changes(season=2026, league_id=7, team_ids=[1]) == (
        SimulationChange(1, CURRENT, 100.0, {"championPct": 0.3}),
        SimulationChange(1, DRAFT_DAY, 10.0, {"championPct": 0.1}),
        SimulationChange(1, CURRENT, 200.0, {"championPct": 0.3}),
    )
    assert log.simulation_changes(season=2025, league_id=7, team_ids=[1]) == ()


def test_each_source_says_when_it_was_last_tried_and_read_and_since_when_it_is_due(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    assert log.sources() == ()
    log.record_attempt(
        source=TEMPLATE, started_at=1.0, finished_at=1.0, outcome="failed"
    )
    assert log.sources() == (SourceState(TEMPLATE, 1.0, None, 1.0),)

    read(log, 2.0)
    log.record_attempt(source="other", started_at=2.5, finished_at=2.5, outcome="read")
    log.record_attempt(
        source=TEMPLATE, started_at=3.0, finished_at=3.0, outcome="failed"
    )
    assert log.sources() == (
        SourceState("other", 2.5, 2.5, 2.5),
        SourceState(TEMPLATE, 3.0, 2.0, 1.0),
    )


def test_a_source_is_due_again_from_its_first_attempt_after_one_not_due(
    tmp_path: Path,
) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def attempt(at: float, outcome: Outcome) -> None:
        log.record_attempt(
            source=INJURY_REPORT, started_at=at, finished_at=at, outcome=outcome
        )

    attempt(1.0, "read")
    attempt(2.0, "not_due")
    assert log.sources() == (SourceState(INJURY_REPORT, 2.0, 1.0, None),)

    attempt(3.0, "failed")
    attempt(4.0, "failed")
    assert log.sources() == (SourceState(INJURY_REPORT, 4.0, 1.0, 3.0),)


def test_a_game_kept_before_live_injury_reports_can_still_be_replayed(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.sqlite3"
    with closing(open_database(path, MIGRATIONS[:14])) as connection:
        connection.execute(
            "INSERT INTO live_stats VALUES (1, 2026, 501, 10, ?)", ('{"3":12}',)
        )
    for readonly in (True, False):
        with closing(open_history_store(path, readonly=readonly)) as history:
            game = history.live_game_at(season=2026, game_id=501, at=1)
            assert game.stats == {10: {3: 12}}
            assert game.injuries == {}
            assert history.live_injury_changes(season=2026, game_id=501, until=1) == ()
            assert history.play_report_changes(season=2026, game_id=501, until=1) == ()


def test_a_reader_opens_the_file_without_changing_it(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    open_history_store(path).close()
    reader = open_history_store(path, readonly=True)
    assert reader.sources() == ()
    with pytest.raises(sqlite3.OperationalError):
        read(reader, 1.0, week(10, 4, '{"53":5}'))
    reader.close()


def test_a_file_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(UnknownSchema):
        open_history_store(path)


def test_a_read_is_judged_against_what_another_writer_kept(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    recorder, tool = open_history_store(path), open_history_store(path)

    assert league(recorder, 1.0, "pending", {"p1": "offer"}) == 1
    # A claim another process filed and kept straight away.
    assert league(tool, 2.0, "pending", {"p1": "offer", "p2": "claim"}) == 1
    # The recorder's next poll sees it too, and keeps nothing new.
    assert league(recorder, 3.0, "pending", {"p1": "offer", "p2": "claim"}) == 0
    # Once the claim runs, the recorder keeps it as gone, though it never kept
    # the claim itself.
    assert league(recorder, 4.0, "pending", {"p1": "offer"}) == 1
    assert pending(path) == {"p1": "offer"}


def test_a_read_begun_before_one_already_kept_keeps_nothing(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    recorder, tool = open_history_store(path), open_history_store(path)

    assert league(recorder, 1.5, "pending", {"p1": "offer"}) == 1
    # The tool reads the league back after a claim lands, while a poll that
    # began before the claim is still reading.
    assert league(tool, 3.5, "pending", {"p1": "offer", "p2": "claim"}) == 1
    # That poll saves last, and keeps nothing of what it saw before the claim.
    assert league(recorder, 2.5, "pending", {"p1": "offer"}) == 0
    assert pending(path) == {"p1": "offer", "p2": "claim"}


def pending(path: Path) -> dict[str, Any]:
    with closing(open_history_store(path, readonly=True)) as reader:
        return dict(
            reader.league_state(season=2026, league_id=7, kind="pending", at=10)
        )


def test_a_slower_refresh_cannot_undo_the_scoring_period(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    with (
        closing(open_history_store(path)) as recorder,
        closing(open_history_store(path)) as tool,
    ):
        for writer, week, start, end in ((recorder, 4, 2, 3), (tool, 3, 1, 4)):
            writer.record_attempt(
                source=LEAGUE,
                started_at=start,
                finished_at=end,
                outcome="read",
                season=2026,
                scope={"league_id": 7, "scoring_period": week},
                facts=[
                    Fact(
                        "league_state",
                        (2026, 7, "status", 0),
                        (json.dumps({"week": week}),),
                    )
                ],
            )
        found = tool.last_kept(source=LEAGUE, season=2026, at=2)
        assert found and found.scope and found.scope["scoring_period"] == 4
        assert tool.league_state(season=2026, league_id=7, kind="status", at=2)[0] == {
            "week": 4
        }
