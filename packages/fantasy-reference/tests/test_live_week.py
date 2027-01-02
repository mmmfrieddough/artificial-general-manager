"""A matchup's odds from the wrong moment, the wrong lineup, or the other side
look as plausible as the right ones."""

import json
import os
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.workers import pool
from fantasy_reference import live_week
from fantasy_reference.live_week import LiveWeek, _odds
from fantasy_reference.model_service import PLAY, keep_odds
from fantasy_state import (
    LEAGUE,
    LIVE,
    MATCHUPS,
    MODEL_RUNS_PATH_VARIABLE,
    NFL_CLUB,
    NFL_GAME,
    PLAYS,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    WEEK,
    Fact,
    SqliteHistory,
    install_profile,
    model_runs_path,
    open_history,
    open_model_runs,
    runner,
    week_runner,
)
from fantasy_state.season_model import SEASON_SEED
from test_recorded import (
    INSTALLATION,
    LEAGUE_ID,
    OUTLOOK,
    SEASON,
    SETTINGS,
    STATUS,
    held,
    kept,
    read,
    side,
    team,
)

EARLY = datetime(2026, 12, 20, 18, tzinfo=UTC)
LATE = EARLY + timedelta(hours=3)
BEFORE = EARLY - timedelta(hours=1)
FIRST, SECOND = 101, 102
CLUBS = {FIRST: (1, 2), SECOND: (3, 4)}
QB, RB, WR, WR2, K = 1, 2, 3, 4, 5
"""A club's players by the last digit of their ids."""

LINES: Mapping[int, tuple[int, dict[int, float]]] = {
    QB: (1, {0: 30, 1: 20, 3: 220, 4: 1.5}),
    RB: (2, {23: 25, 24: 100, 58: 6, 53: 5, 42: 40, 43: 0.25}),
    WR: (3, {58: 12, 53: 8, 42: 100, 43: 0.75}),
    WR2: (3, {58: 10, 53: 7, 42: 80, 43: 0.5}),
    K: (5, {84: 2}),
}
STARTS = {"0": 1, "2": 1, "4": 1, "20": 5}
SLOTS = {1: "[0, 20]", 2: "[2, 20]", 3: "[4, 20]", 5: "[17, 20]", 16: "[16, 20]"}
RULES = {3: 0.04, 4: 4.0, 24: 0.1, 25: 6.0, 53: 1.0, 42: 0.1, 43: 6.0}


def details(player: int, club: int, position: int, status: str = "ACTIVE") -> Fact:
    values = (f"P{player}", club, position, SLOTS[position], status, None, None)
    return Fact("players", (SEASON, player), values)


def line(player: int, stats: Mapping[int, float] | None) -> Fact:
    spelled = None if stats is None else json.dumps(stats)
    return Fact("projections", (SEASON, player, WEEK, 2), (spelled,))


def nfl() -> list[Fact]:
    facts = []
    for club in range(1, 5):
        record = {"id": club, "abbrev": f"C{club}", "byeWeek": 5}
        facts.append(
            Fact("nfl_schedule", (SEASON, NFL_CLUB, club), (json.dumps(record),))
        )
        facts += [details(-16000 - club, club, 16), line(-16000 - club, {99: 2.5})]
        for digit, (position, stats) in LINES.items():
            facts.append(details(club * 10 + digit, club, position))
            facts.append(line(club * 10 + digit, stats))
    for game, kickoff, home in ((FIRST, EARLY, 1), (SECOND, LATE, 3)):
        record = {
            "id": game,
            "scoringPeriodId": 2,
            "homeProTeamId": home,
            "awayProTeamId": home + 1,
            "date": int(kickoff.timestamp() * 1000),
            "startTimeTBD": False,
            "validForLocking": True,
        }
        facts.append(
            Fact("nfl_schedule", (SEASON, NFL_GAME, game), (json.dumps(record),))
        )
    return facts


ROSTERS = {
    1: [held(11, 0), held(12, 2), held(13, 4), held(33, 20)],
    2: [held(31, 0), held(32, 2), held(23, 4), held(24, 20)],
}


def poll(
    history: SqliteHistory,
    at: datetime,
    *more: Fact,
    rosters: Mapping[int, Any] = ROSTERS,
    period: int = 2,
    periods: Mapping[str, list[int]] | None = None,
    tier: str = "NONE",
    week_one: tuple[float, float] = (0.0, 0.0),
    pickups: bool = False,
) -> None:
    """Without `pickups` ESPN lets neither team add anyone."""
    items = [
        {
            "statId": stat,
            "points": points,
            "pointsOverrides": {},
            "isReverseItem": False,
        }
        for stat, points in RULES.items()
    ]
    settings = SETTINGS | {
        "rosterSettings": SETTINGS["rosterSettings"] | {"lineupSlotCounts": STARTS},
        "scoringSettings": SETTINGS["scoringSettings"] | {"scoringItems": items},
    }
    if periods:
        schedule = SETTINGS["scheduleSettings"] | {
            "matchupPeriods": periods,
            "matchupPeriodCount": 1,
        }
        settings["scheduleSettings"] = schedule
    if tier != "NONE":
        # Its regular season is the first period, which is settled.
        schedule = SETTINGS["scheduleSettings"] | {"matchupPeriodCount": 1}
        settings["scheduleSettings"] = schedule
    unlocked: dict[str, list[int]] = {
        "lineupLocked": [],
        "rosterLocked": [],
        "tradeLocked": [],
    }
    players = {(fact.table, fact.key): fact for fact in (*nfl(), *more)}
    read(history, TEMPLATE, {"scoring_period": 2}, list(players.values()), at)
    read(
        history,
        LEAGUE,
        {"league_id": LEAGUE_ID, "scoring_period": 2},
        [
            *kept("settings", {0: settings}),
            *kept("status", {0: STATUS | {"currentMatchupPeriod": period}}),
            *kept(
                "team",
                {
                    n: team(n)
                    | {
                        "currentSimulationResults": OUTLOOK,
                        "isTransactionLocked": not pickups,
                    }
                    for n in (1, 2)
                },
            ),
            *kept("managers", {1: [], 2: []}),
            *kept("roster", dict(rosters)),
            *kept("locks", {1: unlocked, 2: unlocked}),
        ],
        at,
    )
    away, home = (
        side(one, 0.0) | {"pointsByScoringPeriod": {"1": points, "2": 0.0}}
        for one, points in zip((1, 2), week_one, strict=True)
    )
    matchup = {
        "id": 2,
        "matchupPeriodId": period,
        "home": home,
        "away": away,
        "winner": "UNDECIDED",
        "playoffTierType": tier,
    }
    read(
        history,
        MATCHUPS,
        {"league_id": LEAGUE_ID, "matchup_period": period},
        kept("matchup", {2: matchup}),
        at,
    )


def push(history: SqliteHistory, at: datetime, *facts: Fact) -> None:
    read(history, LIVE, {}, list(facts), at)


def state(
    kind: str = "STATUS_IN_PROGRESS",
    *,
    score: tuple[int, int] = (0, 0),
    period: int = 1,
    clock: str = "9:55",
    game: int = FIRST,
) -> Fact:
    record = {
        "status": "post" if kind in ("STATUS_FINAL", "STATUS_CANCELED") else "in",
        "type": kind,
        "period": period,
        "clock": clock,
        "competitors": [
            {"id": club, "score": float(points)}
            for club, points in zip(CLUBS[game], score, strict=True)
        ],
    }
    return Fact("live_games", (SEASON, game), (json.dumps(record),))


def play(
    number: int,
    *,
    yards: int = 4,
    period: int = 1,
    clock: int = 600,
    score: tuple[int, int] = (0, 0),
) -> Fact:
    fields = {
        "type": {"id": "5"},
        "text": f"B up the middle for {yards} yards.",
        "period": {"number": period},
        "clock": {"value": clock},
        "homeScore": score[0],
        "awayScore": score[1],
        "scoringPlay": False,
        "statYardage": yards,
        "start": {"team": 1},
        "end": {"team": 1, "down": 2, "distance": 6, "yardsToEndzone": 61},
        "participants": [{"type": "rusher", "athlete": 12, "order": 1}],
    }
    key = (SEASON, FIRST, int(f"{FIRST}{number}"))
    return Fact("plays", key, (json.dumps(fields), None))


def line_so_far(player: int, stats: Mapping[int, float]) -> Fact:
    return Fact("live_stats", (SEASON, FIRST, player), (json.dumps(stats),))


@pytest.fixture
def history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SqliteHistory]:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(tmp_path / "runs.sqlite3"))
    # One block of runs shows all that most of these tests look for.
    for runs in (
        "WEEK_RUNS",
        "WEEK_CHANGED_RUNS",
        "WEEK_REFINED_RUNS",
        "WEEK_MOST_RUNS",
    ):
        monkeypatch.setattr(week_runner, runs, BLOCK)
    install_profile(INSTALLATION)
    opened = open_history()
    yield opened
    opened.close()


def latest() -> week_runner.Week:
    found = week_runner.latest(SEASON, LEAGUE_ID, 2)
    assert found is not None
    return found


def odds(result: Mapping[str, Any]) -> tuple[float, list[float]]:
    """Team 1's win chance and margins. It is the matchup's away team."""
    (one,) = result["matchups"]
    assert one["home"] == 2
    return 1 - one["win_chance"], [-margin for margin in reversed(one["margins"])]


def standing(result: Mapping[str, Any]) -> dict[str, Any]:
    """An answer without what its last plays did, which depends on those before it."""
    did = ("plays", "effects", "found", "changes")
    return {**result} | {
        part: [{k: v for k, v in one.items() if k not in did} for one in result[part]]
        for part in ("games", "rest")
    }


def worked(week: LiveWeek) -> week_runner.Week:
    """What stands once the queue is worked through."""
    week.look()
    while runner.work([week.kind]):
        pass
    return latest()


def played(week: LiveWeek) -> dict[str, Any]:
    found = worked(week)
    assert found.finished and found.failure is None, found.failure
    assert found.finished.state_at == found.state_at
    result: dict[str, Any] = found.finished.result
    return result


def test_only_a_play_a_stat_a_status_or_a_poll_queues_the_week(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)

    def queued(at: datetime, *facts: Fact) -> bool:
        if facts:
            push(history, at, *facts)
        week.look()
        return latest().state_at == at

    minute = timedelta(minutes=1)
    assert queued(BEFORE)
    assert queued(EARLY + minute, state(), play(1))
    assert not queued(EARLY + 2 * minute, state(clock="9:31"))
    assert queued(EARLY + 3 * minute, state(clock="9:20"), play(2))
    assert queued(EARLY + 4 * minute, line_so_far(12, {23: 2, 24: 8}))
    assert queued(EARLY + 5 * minute, state("STATUS_HALFTIME", clock="0:00", period=2))
    poll(history, EARLY + 6 * minute)
    assert queued(EARLY + 6 * minute)


def test_the_league_is_read_again_only_when_something_it_uses_was_kept(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[int] = []
    inner = live_week._read_league

    def counted(*args: Any, **options: Any) -> Any:
        reads.append(options["attempt"])
        return inner(*args, **options)

    monkeypatch.setattr(live_week, "_read_league", counted)
    week = LiveWeek()
    minute = timedelta(minutes=1)
    poll(history, BEFORE)
    first = played(week)
    assert len(reads) == 1

    poll(history, BEFORE + 5 * minute)
    read(history, PLAYS, {}, [play(1)], BEFORE + 6 * minute)
    second = played(week)
    assert len(reads) == 1
    assert second["matchups"] == first["matchups"]
    assert second["polled_at"] == (BEFORE + 6 * minute).timestamp()

    poll(history, BEFORE + 10 * minute, line(12, {23: 9, 24: 90}))
    assert played(week)["matchups"] != first["matchups"]
    assert len(reads) == 2

    poll(history, BEFORE + 39 * minute, line(12, {23: 9, 24: 90}))
    played(week)
    assert len(reads) == 2
    poll(history, BEFORE + 41 * minute, line(12, {23: 9, 24: 90}))
    played(week)
    assert len(reads) == 3


def failed(history: SqliteHistory, source: str, at: datetime) -> None:
    when = at.timestamp()
    history.record_attempt(
        source=source, started_at=when, finished_at=when, outcome="failed"
    )


def test_a_league_read_before_a_look_failed_is_read_again(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    first = played(week)
    poll(history, BEFORE + timedelta(minutes=5), line(12, {23: 9, 24: 90}))

    def locked(*_: Any, **__: Any) -> None:
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as failing:
        failing.setattr(week_runner, "submit", locked)
        with pytest.raises(sqlite3.OperationalError):
            week.look()
    assert played(week)["matchups"] != first["matchups"]


def test_a_poll_the_league_was_not_read_in_leaves_it_as_of_the_last(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    first = played(week)
    for source in (LEAGUE, MATCHUPS):
        failed(history, source, BEFORE + timedelta(minutes=5))
    assert played(week)["polled_at"] == first["polled_at"]
    # Another process can still answer the state.
    assert played(LiveWeek())["matchups"] == first["matchups"]


def test_a_kickoff_while_a_poll_is_being_kept_locks_its_players(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    second = timedelta(seconds=1)
    poll(history, EARLY - timedelta(minutes=5))
    played(week)
    scope = {"league_id": LEAGUE_ID}
    read(history, LEAGUE, scope | {"scoring_period": 2}, [], EARLY - 5 * second)
    week.look()
    push(history, EARLY + second, state(), play(1))
    week.look()
    read(history, MATCHUPS, scope | {"matchup_period": 2}, [], EARLY + 2 * second)
    played(week)
    assert week._week is not None
    (planned,) = week._week.league.plan.weeks
    assert {
        one.player_id // 10
        for team in planned.rosters.values()
        for one in team
        if one.locked and one.player_id > 0
    } == {1, 2}


def test_a_play_moves_its_own_game_and_the_odds(history: SqliteHistory) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    first = played(week)
    assert week._week is not None and week._kept is not None
    drawn = week._kept[1]._drawn(0)

    # A running back team 1 starts has the game of his life.
    push(
        history,
        EARLY + timedelta(minutes=30),
        state(),
        play(1),
        line_so_far(12, {23: 9, 24: 180, 25: 4}),
    )
    second = played(week)
    assert second["points"] == {"1": 42.0, "2": 0.0}
    again = week._kept[1]._drawn(0)
    assert again[str(SECOND)] is drawn[str(SECOND)]
    assert again[str(FIRST)] is not drawn[str(FIRST)]
    (before, was), (after, now) = odds(first), odds(second)
    assert after > before + 0.2
    assert now[2] > was[2] + 20
    assert now == sorted(now)


@pytest.mark.usefixtures("refining")
def test_a_play_is_given_what_it_did_to_the_odds_shown_before_it(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    before = played(week)
    push(history, EARLY + timedelta(minutes=6), state(clock="9:20"), play(2))
    (one,) = played(week)["games"]
    assert (one["play"], one["effects"]) == (1012, {})

    # The play comes first, and its stat line and score after it.
    minutes = EARLY + timedelta(minutes=7)
    push(history, minutes, state(clock="9:00"), play(3, yards=60))
    first_shown(week)
    push(
        history,
        minutes + timedelta(seconds=6),
        state(clock="9:00"),
        line_so_far(12, {23: 9, 24: 180, 25: 3}),
    )
    after = played(week)
    (one,) = after["games"]
    (was, now) = (found["matchups"][0]["win_chance"] for found in (before, after))
    assert (one["play"], one["plays"]) == (1013, 1)
    # Each chance is off by about 0.03 on this few runs.
    assert one["effects"]["2"] == pytest.approx(now - was, abs=0.06)
    assert now < was - 0.1


def test_the_projected_totals_are_what_the_lineups_score_on_average(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(
        history,
        EARLY + timedelta(minutes=30),
        state(),
        play(1),
        line_so_far(12, {23: 9, 24: 180, 25: 4}),
    )
    (one,) = played(week)["matchups"]
    assert week._week is not None and week._kept is not None
    kept = week._kept[1]
    scores = kept.scored(0, kept.held()).replay(week._week.league.plan).points
    assert one["projected"] == [
        round(float(scores[2, team].mean()), 2) for team in (2, 1)
    ]
    assert one["projected"][1] > 42


def test_only_a_starting_slot_scores(history: SqliteHistory) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(
        history,
        EARLY + timedelta(minutes=30),
        state(),
        play(1),
        # One starts for team 1, one for team 2, and one sits on its bench.
        line_so_far(13, {53: 3, 42: 30}),
        line_so_far(23, {53: 2, 42: 15}),
        line_so_far(24, {53: 9, 42: 90}),
    )
    found = played(week)
    assert found["polled_at"] == BEFORE.timestamp()
    # The first run is worth 0.4 before a stat line has it.
    assert found["points"] == {"1": 6.4, "2": 3.5}
    # The late game has not begun.
    assert found["games"] == [
        {
            "id": FIRST,
            "home": "C1",
            "away": "C2",
            "kickoff": EARLY.timestamp(),
            "score": [0, 0],
            "clock": "Q1 9:55",
            "next": "DOWN",
            "ball": 0,
            "down": 2,
            "distance": 6,
            "yardline": 61,
            "last_play": "B up the middle for 4 yards.",
            "said": "B up the middle for 4 yards",
            "before": None,
            "who": [12],
            "play": 1011,
            "played_at": "Q1 9:55",
            "plays": 1,
            "effects": {},
            "found": {},
            "changes": {},
        }
    ]
    (late,) = found["rest"]
    assert (late["id"], late["over"], late["score"]) == (SECOND, False, [0, 0])
    lineup = {one["id"]: one for one in found["lineups"]["2"]}
    assert lineup[23]["points"] == 3.5
    assert lineup[23]["expected"] > 3.5
    assert (lineup[23]["game"], lineup[23]["slot"]) == (FIRST, 4)
    # As before his game, however it goes.
    assert lineup[23]["projected"] == 22.5
    assert 24 not in lineup
    assert found["counted"] == [
        {
            "id": FIRST,
            "at": (EARLY + timedelta(minutes=30)).timestamp(),
            "teams": [1, 2],
        },
        {
            "id": SECOND,
            "at": (EARLY + timedelta(minutes=30)).timestamp(),
            "teams": [2],
        },
    ]


def test_a_read_kept_between_two_microseconds_is_not_missed(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    week.look()
    for number in range(1, 9):
        at = (EARLY + timedelta(minutes=number)).timestamp() + number * 1.7e-7
        history.record_attempt(
            source=LIVE,
            started_at=at,
            finished_at=at,
            outcome="read",
            season=SEASON,
            scope={},
            facts=[state(clock="15:00"), play(number, clock=900 - 10 * number)],
        )
        week.look()
        assert week._week is not None
        now = week._week.starts[FIRST].start.snapshot.state
        assert now is not None and now.seconds == 3600 - 10 * number


def test_a_score_that_comes_before_its_play_queues_the_week(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    week.look()
    scored = EARLY + timedelta(minutes=6)
    push(history, scored, state(score=(7, 0), clock="9:20"))
    week.look()
    assert latest().state_at == scored


def test_a_look_that_fails_to_queue_is_made_again(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    week = LiveWeek()

    def locked(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    def fails_then_works(at: datetime) -> None:
        with monkeypatch.context() as failing:
            failing.setattr(week_runner, "submit", locked)
            with pytest.raises(sqlite3.OperationalError):
                week.look()
        week.look()
        assert latest().state_at == at

    poll(history, BEFORE)
    fails_then_works(BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    fails_then_works(EARLY + timedelta(minutes=5))


def test_a_feed_gone_quiet_is_named(history: SqliteHistory) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    assert played(week)["held"] == {}
    poll(history, EARLY + timedelta(minutes=10))
    quiet = "ESPN's live feed has gone quiet"
    assert played(week)["held"] == {"C2 at C1": quiet}


def test_a_game_called_off_is_named_and_the_queue_goes_on(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    called_off = state("STATUS_CANCELED", period=2, clock="7:00")
    push(history, BEFORE + timedelta(minutes=5), called_off)
    reason = "C2 at C1: ESPN gives its status as STATUS_CANCELED"
    assert worked(week).failure == reason
    assert week._seen == 4


@pytest.mark.parametrize(
    ("tier", "chance"), [("NONE", 0.5), ("WINNERS_CONSOLATION_LADDER", 1.0)]
)
def test_a_level_playoff_matchup_goes_to_the_higher_seed(
    history: SqliteHistory, tier: str, chance: float
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, tier=tier)
    # Both games over with nobody credited leaves the two level.
    push(
        history,
        LATE + timedelta(hours=4),
        state("STATUS_FINAL", period=4, clock="0:00"),
        state("STATUS_FINAL", period=4, clock="0:00", game=SECOND),
    )
    assert odds(played(week)) == (chance, [0.0] * 5)


def first_shown(week: LiveWeek) -> week_runner.Answer:
    """The first answer given for the state as it now stands."""
    week.look()
    while (found := latest()).finished is None or (
        found.finished.state_at != found.state_at
    ):
        assert runner.work([week.kind])
    return found.finished


def drawn_afresh(week: LiveWeek, runs: int) -> dict[str, Any]:
    """What a process that has drawn nothing gives for the same state."""
    assert week._week is not None
    _, _, result = LiveWeek().advance(
        week._week.state,
        seed=SEASON_SEED,
        done=0,
        saved=None,
        runs=runs,
        deadline=float("inf"),
    )
    return json.loads(json.dumps(result))  # type: ignore[no-any-return]


@pytest.fixture
def refining(history: SqliteHistory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Shows an answer before it settles. Takes `history` to override its runs."""
    monkeypatch.setattr(week_runner, "WEEK_RUNS", 2 * BLOCK)
    monkeypatch.setattr(week_runner, "WEEK_REFINED_RUNS", 4 * BLOCK)
    monkeypatch.setattr(week_runner, "WEEK_MOST_RUNS", 4 * BLOCK)


@pytest.mark.usefixtures("refining")
def test_a_play_is_first_shown_beside_every_run_of_the_games_it_left_alone(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    settled = played(week)
    rest = [part for _, part in week._open]

    push(history, EARLY + timedelta(minutes=6), state(clock="9:20"), play(2))
    shown = first_shown(week)
    assert shown.runs == BLOCK
    assert len(rest) == len(week._open) == 4
    assert all(week._open[n][1] is part for n, part in enumerate(rest))
    assert shown.result["matchups"] != settled["matchups"]
    assert shown.result != drawn_afresh(week, BLOCK)

    assert standing(played(week)) == standing(drawn_afresh(week, 4 * BLOCK))


@pytest.mark.usefixtures("refining")
def test_every_game_is_refined_once_all_have_their_first_runs(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Not a whole number of blocks, as in use.
    monkeypatch.setattr(week_runner, "WEEK_MOST_RUNS", 12 * BLOCK - 200)
    monkeypatch.setattr(live_week, "STEP", BLOCK)
    monkeypatch.setattr(runner, "SLICE_SECONDS", 0)
    week = LiveWeek()
    poll(history, BEFORE)
    played(week)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    assert first_shown(week).runs == BLOCK
    assert week._kept is not None
    kept = week._kept[1]
    seen = []
    while runner.work([week.kind]):
        seen.append((latest().runs, *(kept.held()[str(g)] for g in (FIRST, SECOND))))
    # The one the play left alone keeps all of its runs throughout.
    assert {second for *_, second in seen} == {12 * BLOCK}
    assert [runs for runs, *_ in seen] == sorted(runs for runs, *_ in seen)
    assert seen[-1] == (12 * BLOCK, 12 * BLOCK, 12 * BLOCK)
    found = latest().finished
    assert found and found.runs == 12 * BLOCK
    assert found.result == drawn_afresh(week, 12 * BLOCK)


@pytest.mark.usefixtures("refining")
def test_a_new_lineup_is_answered_before_all_its_runs_are_played(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(week_runner, "WEEK_MOST_RUNS", 12 * BLOCK)
    week = LiveWeek()
    poll(history, BEFORE)
    before = played(week)
    monkeypatch.setattr(runner, "SLICE_SECONDS", 0)
    poll(history, BEFORE + timedelta(minutes=5), rosters=ROSTERS | {1: ROSTERS[1][1:]})
    week.look()
    assert runner.work([week.kind])
    found = latest()
    assert found.finished and found.finished.state_at == found.state_at
    assert found.finished.result["matchups"] != before["matchups"]
    assert found.runs < week_runner.WEEK_MOST_RUNS
    assert played(week) == drawn_afresh(week, 12 * BLOCK)


@pytest.mark.usefixtures("refining")
def test_odds_that_nothing_changed_stay_where_they_settled(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    settled = played(week)["matchups"]
    poll(history, BEFORE + timedelta(minutes=5))
    assert first_shown(week).result["matchups"] == settled


@pytest.mark.usefixtures("refining")
def test_a_poll_that_changes_every_game_takes_more_runs(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    played(week)
    changed = [line(player, {23: 9, 24: 90}) for player in (12, 32)]
    poll(history, BEFORE + timedelta(minutes=5), *changed)
    assert first_shown(week).runs == 2 * BLOCK


@pytest.mark.usefixtures("refining")
def test_the_first_answer_after_a_restart_takes_more_runs(
    history: SqliteHistory,
) -> None:
    poll(history, BEFORE)
    played(LiveWeek())
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    restarted = LiveWeek()
    shown = first_shown(restarted)
    assert shown.runs == 2 * BLOCK
    assert shown.result == drawn_afresh(restarted, 2 * BLOCK)


def test_the_odds_are_those_of_every_pairing() -> None:
    draws = np.random.default_rng(1)
    rest, live = draws.normal(2, 20, 700).round(1), draws.normal(0, 8, 300).round(1)
    every = np.add.outer(rest, live).round(1)
    found = _odds(rest, live, 0.25)
    chance = np.mean(every > 0) + 0.25 * np.mean(every == 0)
    assert np.any(every == 0)
    assert found["win_chance"] == pytest.approx(chance, abs=1e-4)
    percentiles = np.percentile(every, [5, 25, 50, 75, 95])
    assert found["margins"] == pytest.approx(percentiles, abs=0.2)
    rare = np.full(100_000, 6.0)
    rare[0] = -6
    assert _odds(np.zeros(1), rare, 0.5)["win_chance"] < 1
    assert _odds(np.zeros(4), np.full(4, 6.0), 0.5) == {
        "win_chance": 1.0,
        "margins": [6.0] * 5,
    }


def recorded() -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(model_runs_path())) as db:
        return db.execute(
            "SELECT state_at, computed_at, runs, matchups FROM week_odds"
            " WHERE season=? AND league_id=? AND period=2 ORDER BY computed_at",
            (SEASON, LEAGUE_ID),
        ).fetchall()


@pytest.mark.usefixtures("refining")
def test_the_odds_of_every_state_outlast_the_queue(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(week_runner, "WEEK_MOST_RUNS", 12 * BLOCK)
    monkeypatch.setattr(live_week, "STEP", BLOCK)
    monkeypatch.setattr(runner, "SLICE_SECONDS", 0)
    week = LiveWeek()
    kept = None
    shown = []
    poll(history, BEFORE)
    for minute in (0, 1, 2):
        if minute:
            at = EARLY + timedelta(minutes=minute)
            push(history, at, state(), play(minute, yards=20 * minute))
        week.look()
        while runner.work([week.kind]):
            kept = keep_odds(week, kept)
            if (found := latest().finished) and found not in shown:
                shown.append(found)
    rows = recorded()
    assert len({row[0] for row in rows}) == 3
    by_moment = {answer.computed.timestamp(): answer for answer in shown}
    for state_at, computed_at, runs, matchups in rows:
        answer = by_moment[computed_at]
        assert (state_at, runs) == (answer.state_at.timestamp(), answer.runs)
        assert json.loads(matchups) == answer.result["matchups"]
    for state_at in {row[0] for row in rows}:
        given = [a.runs for a in shown if a.state_at.timestamp() == state_at]
        runs = [row[2] for row in rows if row[0] == state_at]
        assert (runs[0], runs[-1]) == (given[0], 12 * BLOCK)
        assert len(runs) < len(given)
        assert all(n in runs or n < 2 * max(r for r in runs if r <= n) for n in given)

    with closing(open_model_runs(readonly=True)) as runs:
        so_far = runs.week(season=SEASON, league_id=LEAGUE_ID, period=2)
    assert [at for at, _ in so_far.chances] == sorted({row[0] for row in rows})
    first, second = so_far.plays
    assert (first["play"], second["play"]) == (1011, 1012)
    assert (first["at"], second["at"]) == tuple(at for at, _ in so_far.chances[1:])
    last = shown[-1].result["games"][0]
    assert {name: second[name] for name in PLAY} == {name: last[name] for name in PLAY}
    assert second["found"].keys() == {"2"}

    # A process that has just started finds the last answer kept already.
    restarted = LiveWeek()
    restarted.look()
    keep_odds(restarted, None)
    assert recorded() == rows


def kept_plays() -> dict[int, Any]:
    with closing(open_model_runs(readonly=True)) as runs:
        found = runs.week(season=SEASON, league_id=LEAGUE_ID, period=2)
    return {one["play"]: one for one in found.plays}


def test_every_play_is_kept_even_one_counted_with_another_or_last(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    played(week)
    last = keep_odds(week, None)
    push(history, EARLY + timedelta(minutes=6), state(clock="9:20"), play(2), play(3))
    played(week)
    last = keep_odds(week, last)
    found = kept_plays()
    assert [(key, one["plays"]) for key, one in found.items()] == [
        (1011, 1),
        (1012, 1),
        (1013, 2),
    ]
    assert (found[1012]["found"], found[1012]["said"]) == (
        {},
        "B up the middle for 4 yards",
    )
    assert found[1013]["found"]

    push(history, EARLY + timedelta(hours=3), state("STATUS_FINAL"), play(4))
    played(week)
    keep_odds(week, last)
    assert kept_plays()[1014]["found"].keys() == {"2"}


def test_an_answer_from_before_plays_were_kept_still_keeps_its_odds(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    played(week)
    found = latest()
    assert found.finished is not None
    result = found.finished.result
    del result["rest"]
    result["games"] = [{"id": FIRST, "play": 1011, "last_play": "B."}]
    monkeypatch.setattr(week_runner, "latest", lambda *_: found)
    assert keep_odds(week, None) == found.finished
    assert len(recorded()) == 1
    assert kept_plays() == {}


def test_odds_that_cannot_be_kept_hold_up_nothing(
    history: SqliteHistory, caplog: pytest.LogCaptureFixture
) -> None:
    model_runs_path().mkdir()
    week = LiveWeek()
    assert keep_odds(week, None) is None
    poll(history, BEFORE)
    played(week)
    assert keep_odds(week, keep_odds(week, None)) == latest().finished
    assert [record.message for record in caplog.records] == ["live odds not kept"]


def test_a_restart_gives_the_same_answer(history: SqliteHistory) -> None:
    poll(history, BEFORE)
    push(history, EARLY + timedelta(minutes=5), state(), play(1))
    first = LiveWeek()
    answer = played(first)
    # The history has moved on, and the state still names its own moments.
    poll(history, EARLY + timedelta(minutes=6), line(33, {58: 40, 53: 35, 42: 400}))
    push(history, EARLY + timedelta(minutes=7), state(), play(2, yards=60))
    assert drawn_afresh(first, BLOCK) == answer


def test_a_game_the_model_cannot_go_on_from_waits_where_it_was(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    last = EARLY + timedelta(hours=2, minutes=50)
    push(
        history,
        last,
        state(score=(20, 20), period=4, clock="0:05"),
        play(1, period=4, clock=5, score=(20, 20)),
    )
    before = played(week)
    assert before["held"] == {}
    ran_out = last + timedelta(minutes=2)
    push(
        history,
        ran_out,
        state(score=(20, 20), period=4, clock="0:00"),
        play(2, period=4, clock=0, score=(20, 20)),
    )
    # A process that starts now finds the same moment.
    for one in (week, LiveWeek()):
        found = played(one)
        why = "its clock ran out, and ESPN has not ended the period"
        assert found["held"] == {"C2 at C1": why}
        assert found["matchups"] == before["matchups"]
        assert one._week is not None
        assert one._week.starts[FIRST].at == last.timestamp()


def withdraw(
    history: SqliteHistory,
    *more: Fact,
    sits: str = "DOUBTFUL",
    rosters: Mapping[int, Any] = ROSTERS,
) -> None:
    """ESPN pulls player 13's projection an hour before the games and gives his
    work to player 14."""
    poll(history, BEFORE - timedelta(days=1), rosters=rosters)
    both = {58: 22, 53: 15, 42: 180, 43: 1.25}
    poll(
        history,
        BEFORE,
        details(13, 1, 3, sits),
        line(13, None),
        line(14, both),
        *more,
        rosters=rosters,
    )


def test_a_withdrawn_player_starts_only_where_he_plays(
    history: SqliteHistory,
) -> None:
    withdraw(history)
    week = LiveWeek()
    result = played(week)
    assert week._week is not None and week._kept is not None
    (planned,) = week._week.league.plan.weeks
    projected = {one.player_id: one.starter.projection for one in planned.rosters[1]}
    assert projected.get(13, 0.0) == 0
    (restored,) = planned.branches
    assert restored.playing == {13}
    assert restored.value[13] > 20

    kept = week._kept[1]
    (scores,) = kept.scores(str(FIRST))
    out = kept.filled(0, kept.held())[str(FIRST)].absent[13]
    assert scores[13][out].max() == 0
    assert scores[13][~out].mean() > 15
    # His replacement has the extra work only without him.
    assert scores[14][out].mean() > restored.value[14] + 8

    (theirs,) = kept.scores(str(SECOND))
    (one,) = result["matchups"]
    filled = np.where(out, theirs[33], scores[13])
    assert one["projected"][1] == pytest.approx(
        (scores[11] + scores[12] + filled).mean(), abs=0.5
    )


def test_a_game_with_nobody_in_doubt_is_drawn_as_before(
    history: SqliteHistory,
) -> None:
    poll(history, BEFORE)
    usual = LiveWeek()
    played(usual)
    assert usual._kept is not None
    (before,) = usual._kept[1].scores(str(SECOND))
    withdraw(history)
    week = LiveWeek()
    played(week)
    assert week._kept is not None
    (after,) = week._kept[1].scores(str(SECOND))
    assert before.keys() == after.keys()
    for player, points in before.items():
        np.testing.assert_array_equal(points, after[player])


def test_a_period_of_two_weeks_counts_the_first_and_waits_for_the_last(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, week_one=(0.0, 60.0), periods={"1": [3], "2": [1, 2]})
    behind = played(week)
    poll(history, BEFORE + timedelta(minutes=5), periods={"1": [3], "2": [1, 2]})
    level = played(week)
    assert odds(behind)[1] == pytest.approx(
        [one - 60 for one in odds(level)[1]], abs=0.02
    )
    assert behind["points"] == {"1": 0, "2": 60}

    poll(history, BEFORE + timedelta(minutes=10), periods={"1": [1], "2": [2, 3]})
    failure = worked(week).failure
    assert failure is not None and failure.startswith("This round runs through week 3")


def test_a_game_that_cannot_be_simulated_costs_only_its_own_matchups(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, line(41, None))
    found = played(week)
    # Both teams have somebody in it who could start.
    reason = "C4 at C3: C4: no passer is projected"
    assert found["unplayed"] == {"1": reason, "2": reason}
    assert (found["matchups"], found["points"]) == ([], {})

    # One who is out cannot count, so his game does not matter to his team.
    rosters = {
        1: [held(11, 0), held(12, 2), held(13, 4), held(33, 20)],
        2: [held(21, 0), held(22, 2), held(23, 4), held(24, 20)],
    }
    poll(
        history,
        BEFORE + timedelta(minutes=5),
        line(41, None),
        details(33, 3, 3, "INJURY_RESERVE"),
        rosters=rosters,
    )
    found = played(week)
    assert found["unplayed"] == {}
    assert 0 < odds(found)[0] < 1

    poll(history, BEFORE + timedelta(minutes=10))
    assert 0 < odds(played(week))[0] < 1


def test_a_player_who_changed_clubs_stays_in_the_game_that_cannot_be_simulated(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, line(11, None))
    poll(
        history,
        EARLY + timedelta(minutes=5),
        line(11, None),
        details(14, 3, 3),
        rosters={1: [held(31, 0), held(32, 2), held(33, 4), held(14, 20)], 2: []},
    )
    assert played(week)["unplayed"] == {"1": "C2 at C1: C1: no passer is projected"}


def test_a_game_with_uneven_projections_is_simulated_and_named(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    assert played(week)["uneven"] == []
    extra = {58: 3, 53: 2, 42: 20, 43: 0.1}
    poll(history, BEFORE + timedelta(minutes=5), details(16, 1, 3), line(16, extra))
    found = played(week)
    assert (found["uneven"], found["unplayed"]) == (["C2 at C1"], {})
    assert 0 < odds(found)[0] < 1


@pytest.mark.usefixtures("refining")
def test_shared_workers_redraw_only_the_changed_game_in_numbered_blocks(
    history: SqliteHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    monkeypatch.setattr(week_runner, "WEEK_CHANGED_RUNS", 2 * BLOCK)
    monkeypatch.setattr(runner, "SLICE_SECONDS", 0)
    with pool() as workers:
        assert workers is not None
        week = LiveWeek(workers)
        poll(history, BEFORE)
        push(history, EARLY + timedelta(minutes=5), state(), play(1))
        assert played(week) == drawn_afresh(week, 4 * BLOCK)
        assert week._kept
        kept = week._kept[1]
        other = kept.scores(str(SECOND))
        push(history, EARLY + timedelta(minutes=6), state(clock="9:20"), play(2))
        week.look()
        assert runner.work([week.kind], workers)
        shown = latest()
        assert shown.failure is None
        assert shown.finished and shown.finished.state_at == shown.state_at
        assert kept.held() == {str(FIRST): 2 * BLOCK, str(SECOND): 4 * BLOCK}
        assert all(a is b for a, b in zip(other, kept.scores(str(SECOND)), strict=True))
        assert standing(played(week)) == standing(drawn_afresh(week, 4 * BLOCK))


def test_reports_alone_change_the_draw_and_playing_beats_a_stale_tag(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    minute = timedelta(minutes=1)
    push(history, EARLY + minute, state(), play(1))
    played(week)
    assert week._week is not None
    poll(history, EARLY + 2 * minute, details(12, 1, 2, "QUESTIONABLE"))
    played(week)
    assert week._week.starts[FIRST].start.snapshot.injuries == {12: 0}
    report = {
        "status": "Questionable",
        "shortComment": "B won't return to Sunday's game.",
    }
    push(
        history,
        EARLY + 3 * minute,
        Fact("live_injuries", (SEASON, FIRST, 12), (json.dumps(report),)),
    )
    played(week)
    assert week._week.starts[FIRST].start.snapshot.injuries == {12: None}
    poll(history, EARLY + 4 * minute, details(12, 1, 2, "OUT"))
    played(week)
    assert week._week.league.sits[12] == 1
    push(history, EARLY + 5 * minute, play(2))
    played(week)
    assert week._week.starts[FIRST].start.snapshot.returned == {12}
    assert not week._week.for_draw().sits.get(12)


def test_a_starter_in_doubt_is_expected_to_score_what_he_does_when_he_plays(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()

    def starter(player: int, team: str = "2") -> dict[str, Any]:
        lineup = played(week)["lineups"][team]
        found: dict[str, Any] = next(one for one in lineup if one["id"] == player)
        return found

    poll(history, BEFORE, details(32, 3, 2, "QUESTIONABLE"))
    doubtful = starter(32)
    assert week._week is not None and week._kept is not None
    sits = week._week.league.sits[32]
    assert 0 < sits < 0.9
    assert doubtful["tag"] == "QUESTIONABLE"
    assert doubtful["plays"] == round(1 - sits, 2)
    points = np.concatenate([one[32] for one in week._kept[1].scores(str(SECOND))])
    # He scores nothing in the runs he sits, and hardly ever where he plays.
    assert doubtful["expected"] == pytest.approx(points[points != 0].mean(), rel=0.03)
    assert doubtful["expected"] > 1.1 * points.mean()

    poll(history, BEFORE + timedelta(minutes=5), details(32, 3, 2, "OUT"))
    out = starter(32)
    assert (out["expected"], out["tag"]) == (0, "OUT")

    # Under way, everything that can still happen counts.
    poll(history, BEFORE + timedelta(minutes=10), details(12, 1, 2, "QUESTIONABLE"))
    before = starter(12, "1")
    push(history, EARLY + timedelta(minutes=1), state(), play(1))
    after = starter(12, "1")
    assert before["game"] == after["game"] == FIRST
    scores = np.concatenate([one[12] for one in week._kept[1].scores(str(FIRST))])
    assert after["expected"] == round(float(scores.mean()), 2)


def test_what_a_starter_was_expected_to_score_is_kept_from_before_his_game(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()

    def kept() -> dict[int, float]:
        keep_odds(week, None)
        with closing(open_model_runs(readonly=True)) as runs:
            return runs.players(season=SEASON, league_id=LEAGUE_ID, period=2)

    poll(history, BEFORE)
    lineups = played(week)["lineups"]
    before = {one["id"]: one["expected"] for row in lineups.values() for one in row}
    assert kept() == before
    push(
        history,
        EARLY + timedelta(minutes=30),
        state(),
        play(1),
        line_so_far(12, {23: 9, 24: 180, 25: 4}),
    )
    now = {one["id"]: one["expected"] for one in played(week)["lineups"]["1"]}
    assert now[12] > before[12] + 10
    assert kept()[12] == before[12]


def test_a_game_that_can_no_longer_be_simulated_leaves_the_rest_their_odds(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE)
    assert played(week)["lineups"]["1"][0]["game"] == FIRST
    # His club's only passer has no projection left.
    poll(history, BEFORE + timedelta(minutes=5), line(11, None))
    found = played(week)
    assert found["unplayed"]
    lineup = {one["id"]: one for one in found["lineups"]["1"]}
    gone = [lineup[12][name] for name in ("game", "expected", "plays")]
    assert gone == [None, None, None]
