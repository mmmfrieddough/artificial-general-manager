"""A league read from the history that came back wrong, or passed off as current
when the recorder had stopped reading it, would orient a turn from the wrong
league with nothing to say so."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from espn_fantasy import ActivityTopic
from espn_fantasy.league_activity import Activity
from fantasy_reference import DatasetState, SourceNote
from fantasy_reference.assembly import RECORDED_CURRENT, RECORDED_LIMIT, _recorded
from fantasy_reference.tape import material
from fantasy_state import (
    ACTIVITY,
    LEAGUE,
    MATCHUPS,
    NFL_CLUB,
    NFL_GAME,
    TEMPLATE,
    Fact,
    Installation,
    SqliteHistory,
    open_history_store,
)

SEASON = 2026
LEAGUE_ID = 7
READ_AT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)
INSTALLATION = Installation(season=SEASON, league_id=LEAGUE_ID, team_id=1)

SETTINGS: dict[str, Any] = {
    "name": "Test League",
    "size": 2,
    "acquisitionSettings": {
        "acquisitionBudget": 100,
        "acquisitionLimit": -1,
        "acquisitionType": "WAIVERS_TRADITIONAL",
        "isUsingAcquisitionBudget": False,
        "matchupAcquisitionLimit": -1.0,
        "matchupLimitPerScoringPeriod": True,
        "transactionLockingEnabled": False,
        "finalPlaceTransactionEligible": 0,
        "minimumBid": 1,
        "waiverHours": 24,
        "waiverOrderReset": True,
        "waiverProcessDays": ["WEDNESDAY"],
        "waiverProcessHour": 11,
    },
    "rosterSettings": {
        "isUsingUndroppableList": False,
        "lineupLocktimeType": "INDIVIDUAL_GAME",
        "lineupSlotCounts": {"0": 1, "20": 5},
        "positionLimits": {},
        "rosterLocktimeType": "INDIVIDUAL_GAME",
    },
    "scheduleSettings": {
        "playoffTeamCount": 2,
        "playoffSeedingRule": "TOTAL_POINTS_SCORED",
        "playoffReseed": False,
        "consolationLadderDisabled": False,
        "matchupPeriodCount": 2,
        "matchupPeriods": {"1": [1], "2": [2], "3": [3]},
        "divisions": [{"id": 0, "name": "League Standings"}],
    },
    "scoringSettings": {
        "matchupTieRule": "NONE",
        "matchupTieRuleBy": 0,
        "playoffMatchupTieRule": "NONE",
        "playoffMatchupTieRuleBy": 0,
        "scoringType": "H2H_POINTS",
        "scoringItems": [],
    },
    "tradeSettings": {
        "deadlineDate": 1796230800000,
        "max": -1,
        "revisionHours": 24,
        "vetoVotesRequired": 1,
    },
}
STATUS = {
    "currentMatchupPeriod": 2,
    "finalScoringPeriod": 3,
    "firstScoringPeriod": 1,
    "isActive": True,
}


def team(team_id: int) -> dict[str, Any]:
    """A team as the history keeps it: `mTeam`'s record, with no owners."""
    return {
        "id": team_id,
        "abbrev": f"T{team_id}",
        "name": f"Team {team_id}",
        "playoffSeed": team_id,
        "divisionId": 0,
        "waiverRank": team_id,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 2 - team_id,
                "losses": team_id - 1,
                "ties": 0,
                "pointsFor": 100.0,
                "pointsAgainst": 90.0,
                "gamesBack": 0.0,
                "streakType": "WIN",
                "streakLength": 1,
            },
        },
    }


def kept(kind: str, records: dict[Any, Any]) -> list[Fact]:
    return [
        Fact("league_state", (SEASON, LEAGUE_ID, kind, key), (json.dumps(record),))
        for key, record in records.items()
    ]


def read(
    history: SqliteHistory,
    source: str,
    scope: dict[str, Any],
    facts: list[Fact],
    at: datetime = READ_AT,
    *,
    failed: bool = False,
) -> None:
    history.record_attempt(
        source=source,
        started_at=at.timestamp() - 1,
        finished_at=at.timestamp(),
        outcome="failed" if failed else "read",
        failure="refused" if failed else None,
        season=SEASON,
        scope=scope,
        facts=facts,
    )


OUTLOOK = {
    "modeRecord": {"wins": 3, "losses": 0, "ties": 0},
    "playoffClinchType": "PLAYOFFS",
    "playoffPct": 1.0,
}

LEAGUE_FACTS = [
    *kept("settings", {0: SETTINGS}),
    *kept("status", {0: STATUS}),
    *kept("team", {1: team(1) | {"currentSimulationResults": OUTLOOK}, 2: team(2)}),
    *kept("managers", {1: ["Pat Smith"], 2: []}),
]


def move(transaction_id: str, period: int) -> dict[str, Any]:
    """A transaction as a transaction view sends it, and the history keeps it."""
    return {
        "id": transaction_id,
        "teamId": 1,
        "type": "FREEAGENT",
        "status": "EXECUTED",
        "executionType": "EXECUTE",
        "scoringPeriodId": period,
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": int(READ_AT.timestamp() * 1000),
        "items": [],
    }


ALL = (
    "NFL schedule",
    "league settings",
    "standings",
    "outstanding transactions",
    "transaction history",
    "league activity feed",
    "fantasy schedule",
)


def read_activity(
    history: SqliteHistory, topics: dict[str, Any], at: datetime = READ_AT
) -> None:
    read(history, ACTIVITY, {"league_id": LEAGUE_ID}, kept("activity", topics), at)


def side(team_id: int, points: float, **live: float) -> dict[str, Any]:
    return {"teamId": team_id, "totalPoints": points, **live}


MATCHUP_FACTS = kept(
    "matchup",
    {
        1: {
            "id": 1,
            "matchupPeriodId": 1,
            "home": side(1, 101.5),
            "away": side(2, 88.0),
            "winner": "HOME",
            "playoffTierType": "NONE",
        },
        2: {
            "id": 2,
            "matchupPeriodId": 2,
            "home": side(2, 0.0, totalPointsLive=12.0, totalProjectedPointsLive=95.5),
            "away": side(1, 0.0, totalPointsLive=7.5, totalProjectedPointsLive=99.0),
            "winner": "UNDECIDED",
            "playoffTierType": "NONE",
        },
    },
)

KICKOFF = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
NFL_FACTS = [
    Fact("nfl_schedule", (SEASON, kind, record["id"]), (json.dumps(record),))
    for kind, record in (
        (NFL_CLUB, {"id": 1, "abbrev": "Atl", "byeWeek": 5}),
        (NFL_CLUB, {"id": 2, "abbrev": "Buf", "byeWeek": 7}),
        (
            NFL_GAME,
            {
                "id": 11,
                "scoringPeriodId": 2,
                "homeProTeamId": 1,
                "awayProTeamId": 2,
                "date": int(KICKOFF.timestamp() * 1000),
                "startTimeTBD": False,
                "validForLocking": True,
            },
        ),
    )
]


def read_matchups(history: SqliteHistory, at: datetime = READ_AT) -> None:
    scope = {"league_id": LEAGUE_ID, "matchup_period": 2}
    read(history, MATCHUPS, scope, MATCHUP_FACTS, at)


def read_template(history: SqliteHistory, at: datetime = READ_AT) -> None:
    read(history, TEMPLATE, {"first_week": 2}, NFL_FACTS, at)


def read_beside_the_league(history: SqliteHistory, at: datetime = READ_AT) -> None:
    read_activity(history, {}, at)
    read_matchups(history, at)
    read_template(history, at)


@pytest.fixture
def history(tmp_path: Path) -> SqliteHistory:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 2}, LEAGUE_FACTS)
    read_beside_the_league(history)
    return history


def test_the_league_and_its_standings_are_what_the_recorder_kept(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []

    kept = _recorded(notes, history, INSTALLATION, now=READ_AT + timedelta(minutes=1))

    assert notes == []
    assert kept.league is not None and kept.teams is not None
    assert (kept.league.name, kept.league.current_scoring_period) == ("Test League", 2)
    first, second = kept.teams
    assert first.owners == ("Pat Smith",)
    assert first.playoff_outlook is not None
    assert first.playoff_outlook.clinch == "PLAYOFFS"
    assert second.playoff_outlook is None


def test_what_is_pending_and_the_moves_the_window_reaches_are_what_was_kept(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(
        history,
        LEAGUE,
        {"league_id": LEAGUE_ID, "scoring_period": 5},
        [
            *LEAGUE_FACTS,
            *kept("pending", {"p1": move("p1", 5) | {"status": "PENDING"}}),
            *kept("transaction", {"old": move("old", 2), "new": move("new", 4)}),
        ],
    )
    read_beside_the_league(history)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert notes == []
    assert kept_now.pending is not None and kept_now.history is not None
    assert [record.transaction_id for record in kept_now.pending] == ["p1"]
    # Period 2 is outside the three the window reaches from period 5.
    assert [record.transaction_id for record in kept_now.history] == ["new"]


def test_a_league_read_with_a_part_that_failed_still_orients_the_turn(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2, "failed": {"waivers": "x"}}
    read(history, LEAGUE, scope, LEAGUE_FACTS, failed=True)
    read_beside_the_league(history)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert (kept_now.league is None, kept_now.teams is None, notes) == (
        False,
        False,
        [],
    )


def test_a_league_the_recorder_has_not_read_lately_says_when_it_was_read(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []
    later = READ_AT + timedelta(seconds=RECORDED_CURRENT + 1)

    assert _recorded(notes, history, INSTALLATION, now=later).league is not None
    assert notes == [
        SourceNote(
            dataset,
            DatasetState.STORED,
            "the recorder has not read it since",
            retrieved_at=READ_AT,
        )
        for dataset in ALL
    ]


def test_a_league_the_recorder_last_read_over_a_day_ago_is_not_shown(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []
    later = READ_AT + timedelta(seconds=RECORDED_LIMIT + 1)

    assert _recorded(notes, history, INSTALLATION, now=later).league is None
    assert [(note.dataset, note.state) for note in notes] == [
        (dataset, DatasetState.UNAVAILABLE) for dataset in ALL
    ]


def test_a_league_bound_since_the_recorder_s_last_read_is_unread(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []
    rebound = Installation(season=SEASON, league_id=LEAGUE_ID + 1, team_id=1)

    kept_now = _recorded(notes, history, rebound, now=READ_AT)

    assert kept_now.league is None and kept_now.schedule is None
    assert kept_now.nfl is not None
    assert {note.detail for note in notes} == {
        "the recorder has not read the league yet"
    }


def test_a_history_that_cannot_be_read_costs_the_turn_only_what_it_holds(
    history: SqliteHistory,
) -> None:
    history.close()
    notes: list[SourceNote] = []

    assert _recorded(notes, history, INSTALLATION, now=READ_AT).league is None
    assert [(note.dataset, note.state) for note in notes] == [
        (dataset, DatasetState.UNAVAILABLE) for dataset in ALL
    ]


def test_with_no_history_every_dataset_it_holds_is_named_and_none_is_shown() -> None:
    notes: list[SourceNote] = []

    assert _recorded(notes, None, INSTALLATION, now=READ_AT).league is None
    assert [note.dataset for note in notes] == list(ALL)


def test_another_teams_trade_and_a_settings_change_are_told_from_the_kept_feed(
    history: SqliteHistory,
) -> None:
    stamp = int(READ_AT.timestamp() * 1000)

    def topic(kind: str, posted: int, **message: Any) -> dict[str, Any]:
        return {
            "type": kind,
            "date": posted,
            "messages": [{"id": "m", "date": posted, **message}],
        }

    accepted = move("a1", 2) | {
        "type": "TRADE_ACCEPT",
        "status": None,
        "relatedTransactionId": "offer",
    }
    swap = {"targetId": 99, "from": 1, "to": 2}
    read(
        history,
        LEAGUE,
        {"league_id": LEAGUE_ID, "scoring_period": 2},
        [*LEAGUE_FACTS, *kept("transaction", {"a1": accepted})],
        READ_AT + timedelta(minutes=5),
    )
    trade, setting = "ACTIVITY_TRANSACTIONS", "ACTIVITY_SETTINGS"
    read_activity(
        history,
        {
            "t1": {"id": "t1", **topic(trade, stamp + 40, messageTypeId=224, **swap)},
            "t2": {"id": "t2", **topic(trade, stamp + 9000, messageTypeId=244, **swap)},
            "t3": {
                "id": "t3",
                **topic(
                    setting, stamp + 5000, messageTypeId=177, **{"from": 4, "to": 3}
                ),
            },
        },
        READ_AT + timedelta(minutes=5),
    )
    now = READ_AT + timedelta(minutes=6)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=now)
    assert notes == []
    assert kept_now.history is not None and kept_now.feed is not None
    changed, traded = (
        event.happened
        for event in material(kept_now.history, kept_now.feed, now=now).events
    )

    assert isinstance(changed, ActivityTopic) and isinstance(traded, Activity)
    assert (changed.messages[0].previous_value, changed.messages[0].value) == ("4", "3")
    assert traded.outcome == "executed"
    assert [item.player_id for item in traded.record.items] == [99]


def test_a_feed_not_read_yet_costs_the_turn_only_the_feed(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 2}, LEAGUE_FACTS)
    read_matchups(history)
    read_template(history)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert kept_now.history is not None and kept_now.feed is None
    assert notes == [
        SourceNote(
            "league activity feed",
            DatasetState.UNAVAILABLE,
            "the recorder has not read it yet",
        )
    ]


def test_a_feed_the_recorder_stopped_reading_is_dated_by_its_own_read(
    history: SqliteHistory,
) -> None:
    later = READ_AT + timedelta(seconds=RECORDED_CURRENT + 1)
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2}
    read(history, LEAGUE, scope, LEAGUE_FACTS, later)
    read_matchups(history, later)
    read_template(history, later)
    notes: list[SourceNote] = []

    _recorded(notes, history, INSTALLATION, now=later)

    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        ("league activity feed", READ_AT)
    ]


def test_a_feed_last_read_over_a_day_ago_is_not_shown(history: SqliteHistory) -> None:
    later = READ_AT + timedelta(seconds=RECORDED_LIMIT + 1)
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2}
    read(history, LEAGUE, scope, LEAGUE_FACTS, later)
    read_matchups(history, later)
    read_template(history, later)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=later)

    assert kept_now.league is not None and kept_now.feed is None
    assert [(note.dataset, note.state) for note in notes] == [
        ("league activity feed", DatasetState.UNAVAILABLE)
    ]


def test_the_schedules_are_what_the_recorder_kept(history: SqliteHistory) -> None:
    kept_now = _recorded([], history, INSTALLATION, now=READ_AT)

    assert kept_now.schedule is not None and kept_now.nfl is not None
    assert [one.points for one in kept_now.schedule.weekly_scores(1)] == [101.5]
    meeting = kept_now.schedule.meeting(1, scoring_period=2)
    assert meeting is not None
    assert [(one.team_id, one.points, one.projected_points) for one in meeting] == [
        (1, 7.5, 99.0),
        (2, 12.0, 95.5),
    ]
    game = kept_now.nfl.team_week(2, 2).game
    assert game is not None and game.kickoff == KICKOFF


@pytest.mark.parametrize(
    ("dataset", "stopped"),
    [("fantasy schedule", read_matchups), ("NFL schedule", read_template)],
)
def test_a_schedule_the_recorder_stopped_reading_is_dated_by_its_own_read(
    tmp_path: Path, dataset: str, stopped: Callable[[SqliteHistory, datetime], None]
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    later = READ_AT + timedelta(seconds=RECORDED_CURRENT + 1)
    stopped(history, READ_AT)
    read(
        history,
        LEAGUE,
        {"league_id": LEAGUE_ID, "scoring_period": 2},
        LEAGUE_FACTS,
        later,
    )
    read_activity(history, {}, later)
    for again in (read_matchups, read_template):
        if again is not stopped:
            again(history, later)
    notes: list[SourceNote] = []

    _recorded(notes, history, INSTALLATION, now=later)

    assert [(note.dataset, note.retrieved_at) for note in notes] == [(dataset, READ_AT)]


def test_an_nfl_schedule_that_keeps_failing_is_dated_by_the_last_one_read(
    history: SqliteHistory,
) -> None:
    later = READ_AT + timedelta(seconds=RECORDED_CURRENT + 1)
    scope = {"first_week": 2, "failed": {"NFL schedule": "transport"}}
    read(history, TEMPLATE, scope, [], later, failed=True)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=later)

    assert kept_now.nfl is not None
    assert [n.retrieved_at for n in notes if n.dataset == "NFL schedule"] == [READ_AT]


def test_the_matchups_keep_the_period_they_were_read_in(
    history: SqliteHistory,
) -> None:
    """A league read that has moved to the next period would settle a matchup on
    the score it had when the matchups were last read."""
    scope = {"league_id": LEAGUE_ID, "scoring_period": 3}
    moved_on = kept("status", {0: STATUS | {"currentMatchupPeriod": 3}})
    read(history, LEAGUE, scope, moved_on)

    kept_now = _recorded([], history, INSTALLATION, now=READ_AT)

    assert kept_now.league is not None and kept_now.schedule is not None
    assert kept_now.league.current_scoring_period == 3
    assert kept_now.schedule.current_matchup_period == 2


def test_matchups_kept_without_their_period_take_the_league_s(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 2}, LEAGUE_FACTS)
    read(history, MATCHUPS, {"league_id": LEAGUE_ID}, MATCHUP_FACTS)

    schedule = _recorded([], history, INSTALLATION, now=READ_AT).schedule

    assert schedule is not None and schedule.current_matchup_period == 2


def test_last_season_s_matchups_and_feed_are_not_taken_for_this_season_s(
    history: SqliteHistory,
) -> None:
    history.record_attempt(
        source=LEAGUE,
        started_at=READ_AT.timestamp(),
        finished_at=READ_AT.timestamp(),
        outcome="read",
        season=SEASON + 1,
        scope={"league_id": LEAGUE_ID, "scoring_period": 1},
        facts=[
            Fact(fact.table, (SEASON + 1, *fact.key[1:]), fact.values)
            for fact in LEAGUE_FACTS
        ],
    )
    notes: list[SourceNote] = []
    rolled = Installation(season=SEASON + 1, league_id=LEAGUE_ID, team_id=1)

    kept_now = _recorded(notes, history, rolled, now=READ_AT)

    assert kept_now.league is not None
    assert (kept_now.schedule, kept_now.feed, kept_now.nfl) == (None, None, None)
    assert {note.dataset for note in notes} == {
        "fantasy schedule",
        "league activity feed",
        "NFL schedule",
    }
