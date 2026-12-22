"""A league read from the history that came back wrong, or passed off as current
when the recorder had stopped reading it, would orient a turn from the wrong
league with nothing to say so."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from espn_fantasy.league_activity import UNSETTLED
from fantasy_reference import DatasetState, SourceNote
from fantasy_reference.assembly import RECORDED_CURRENT, RECORDED_LIMIT, _recorded
from fantasy_state import (
    LEAGUE,
    Fact,
    Installation,
    Listing,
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
    "league settings",
    "standings",
    "outstanding transactions",
    "transaction history",
    "recent activity",
)


@pytest.fixture
def history(tmp_path: Path) -> SqliteHistory:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 2}, LEAGUE_FACTS)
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
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert notes == []
    assert kept_now.pending is not None and kept_now.history is not None
    assert [record.transaction_id for record in kept_now.pending] == ["p1"]
    # Period 2 is outside the three the window reaches from period 5.
    assert [record.transaction_id for record in kept_now.history] == ["new"]


LATER = READ_AT + timedelta(minutes=5)
SCOPE = {"league_id": LEAGUE_ID, "scoring_period": 2}

TRADED = {
    "playerId": 11,
    "type": "TRADE",
    "fromTeamId": 1,
    "toTeamId": 2,
    "fromLineupSlotId": -1,
    "toLineupSlotId": -1,
}
REVIEWING = move("t1", 2) | {
    "type": "TRADE_ACCEPT",
    "status": "PENDING",
    "items": [TRADED],
}
"""A trade between two other teams as the pending view names it in review."""

ACCEPTANCE = move("a1", 2) | {
    "type": "TRADE_ACCEPT",
    "status": None,
    "relatedTransactionId": "t1",
}
"""All the bound team's own records say of it: accepted, with nobody named."""

CAST = READ_AT + timedelta(minutes=2)
"""Between the two reads."""


def veto_vote(team: int, at: datetime) -> dict[str, Any]:
    return move("v1", 2) | {
        "type": "TRADE_VETO",
        "teamId": team,
        "relatedTransactionId": "t1",
        "proposedDate": int(at.timestamp() * 1000),
    }


ON_ONE = {1: [{"playerId": 11, "acquisitionType": "DRAFT"}], 2: []}
ON_TWO = {
    1: [],
    2: [
        {
            "playerId": 11,
            "acquisitionType": "TRADE",
            "acquisitionDate": int(LATER.timestamp() * 1000),
        }
    ],
}


def poll(
    history: SqliteHistory,
    at: datetime,
    *,
    pending: dict[str, Any],
    **kinds: dict[Any, Any],
) -> None:
    """One read of the league, with what is pending read whole."""
    facts = [fact for kind, records in kinds.items() for fact in kept(kind, records)]
    history.record_attempt(
        source=LEAGUE,
        started_at=at.timestamp() - 1,
        finished_at=at.timestamp(),
        outcome="read",
        season=SEASON,
        scope=SCOPE,
        facts=[*facts, *kept("pending", pending)],
        listed=[
            Listing(
                "league_state",
                (SEASON, LEAGUE_ID, "pending"),
                frozenset((SEASON, LEAGUE_ID, "pending", key) for key in pending),
            )
        ],
    )


def review(tmp_path: Path, then: dict[str, dict[Any, Any]], **first: Any) -> Any:
    """What the turn after two reads makes of the one trade: under review at
    the first unless `first` says otherwise, and gone from review at the
    second, which keeps `then`."""
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, SCOPE, LEAGUE_FACTS)
    poll(
        history,
        READ_AT,
        **{
            "pending": {"t1": REVIEWING},
            "transaction": {"a1": ACCEPTANCE},
            "roster": ON_ONE,
            **first,
        },
    )
    poll(history, LATER, pending={}, **then)
    notes: list[SourceNote] = []
    kept_now = _recorded(notes, history, INSTALLATION, now=LATER)
    assert notes == []
    assert kept_now.reviews is not None
    return kept_now.reviews.get("t1")


def test_a_trade_still_in_review_is_named_and_given_no_ending(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, SCOPE, LEAGUE_FACTS)
    poll(history, READ_AT, pending={"t1": REVIEWING}, transaction={"a1": ACCEPTANCE})

    reviews = _recorded([], history, INSTALLATION, now=READ_AT).reviews

    assert reviews is not None
    assert [item.player_id for item in reviews["t1"].items] == [11]
    assert reviews["t1"].outcome == "accepted"


def test_a_trade_executed_where_its_players_arrived_as_it_left_review(
    tmp_path: Path,
) -> None:
    ended = review(tmp_path, {"roster": ON_TWO})

    assert (ended.outcome, ended.settled_at) == ("executed", LATER)


def test_a_trade_was_vetoed_where_its_votes_reached_the_league_s_number(
    tmp_path: Path,
) -> None:
    ended = review(tmp_path, {"transaction": {"v1": veto_vote(3, CAST)}})

    assert (ended.outcome, ended.settled_at) == ("vetoed", CAST)


def test_a_team_that_vetoed_and_then_approved_is_not_counted_again(
    tmp_path: Path,
) -> None:
    """Its old vote is still among the records, and the trade as last kept
    says what it answered in the end."""
    changed_its_mind = veto_vote(3, READ_AT - timedelta(minutes=1))
    reviewing = REVIEWING | {"teamActions": {"3": "ACCEPTED"}}

    ended = review(
        tmp_path,
        {},
        pending={"t1": reviewing},
        transaction={"a1": ACCEPTANCE, "v1": changed_its_mind},
    )

    assert ended.outcome == UNSETTLED


def test_a_trade_that_executed_before_a_read_saw_it_gone_still_executed(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, SCOPE, LEAGUE_FACTS)
    review_begins = {"pending": {"t1": REVIEWING}, "transaction": {"a1": ACCEPTANCE}}
    poll(history, READ_AT, roster=ON_ONE, **review_begins)
    poll(history, CAST, pending={"t1": REVIEWING}, roster=ON_TWO)
    poll(history, LATER, pending={})

    reviews = _recorded([], history, INSTALLATION, now=LATER).reviews

    assert reviews is not None and reviews["t1"].outcome == "executed"


def test_a_trade_that_left_review_with_nothing_to_say_why_claims_no_ending(
    tmp_path: Path,
) -> None:
    assert review(tmp_path, {}).outcome == UNSETTLED


def test_a_trade_never_kept_in_review_is_named_from_the_read_that_saw_it_accepted(
    tmp_path: Path,
) -> None:
    """A league with no review executes a trade as it is accepted, so the
    pending view never holds it."""
    ended = review(
        tmp_path,
        {"transaction": {"a1": ACCEPTANCE}, "roster": ON_TWO},
        pending={},
        transaction={},
    )

    assert (ended.outcome, ended.settled_at) == ("executed", LATER)
    assert [
        (item.player_id, item.from_team_id, item.to_team_id) for item in ended.items
    ] == [(11, 1, 2)]


def test_a_trade_never_kept_in_review_is_left_unnamed_without_rosters_from_before(
    tmp_path: Path,
) -> None:
    unseen = review(
        tmp_path,
        {"transaction": {"a1": ACCEPTANCE}, "roster": ON_TWO},
        pending={},
        transaction={},
        roster={},
    )

    assert unseen is None


def test_a_trade_never_kept_in_review_takes_no_players_of_a_trade_between_others(
    tmp_path: Path,
) -> None:
    accepted_by_another = ACCEPTANCE | {"teamId": 3}

    unseen = review(
        tmp_path,
        {"transaction": {"a1": accepted_by_another}, "roster": ON_TWO},
        pending={},
        transaction={},
    )

    assert unseen is None


def test_a_settings_change_is_what_differs_between_two_reads_of_the_settings(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, SCOPE, LEAGUE_FACTS)
    poll(history, LATER, pending={}, settings={0: SETTINGS | {"name": "Renamed"}})

    settings = _recorded([], history, INSTALLATION, now=LATER).settings

    assert settings is not None
    assert [(change.at, change.changes) for change in settings] == [
        (LATER, (("name", "Test League", "Renamed"),))
    ]


def test_a_league_read_with_a_part_that_failed_still_orients_the_turn(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2, "failed": {"waivers": "x"}}
    read(history, LEAGUE, scope, LEAGUE_FACTS, failed=True)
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

    assert _recorded(notes, history, rebound, now=READ_AT).league is None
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
