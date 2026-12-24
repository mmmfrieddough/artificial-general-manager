"""A league read from the history that came back wrong, or passed off as current
when the recorder had stopped reading it, would orient a turn from the wrong
league with nothing to say so."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from espn_fantasy import FREE_AGENCY, ActivityTopic
from espn_fantasy.league_activity import Activity
from fantasy_data import Headline, TaggedAthlete, headline_record
from fantasy_reference import SourceNote
from fantasy_reference.assembly import RECORDED_LIMIT, Inactives, _recorded
from fantasy_reference.tape import material
from fantasy_state import (
    ACTIVITY,
    HEADLINES,
    HEADLINES_EVERY,
    INACTIVES,
    LEAGUE,
    LIVE,
    MATCHUPS,
    NFL_CLUB,
    NFL_GAME,
    NFL_TRANSACTIONS,
    NFL_TRANSACTIONS_EVERY,
    POLL_INTERVAL,
    TEMPLATE,
    Fact,
    Installation,
    SqliteHistory,
    open_history_store,
    projections_moved,
)
from fantasy_state.history import Outcome

SEASON = 2026
LEAGUE_ID = 7
READ_AT = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)
INSTALLATION = Installation(season=SEASON, league_id=LEAGUE_ID, team_id=1)

RECEPTIONS = 53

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
        "scoringItems": [
            {
                "statId": RECEPTIONS,
                "points": 1.0,
                "pointsOverrides": {"2": 0.5},
                "isReverseItem": False,
            }
        ],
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
    season: int = SEASON,
    failed: bool = False,
) -> None:
    history.record_attempt(
        source=source,
        started_at=at.timestamp() - 1,
        finished_at=at.timestamp(),
        outcome="failed" if failed else "read",
        failure="refused" if failed else None,
        season=season,
        scope=scope,
        facts=facts,
    )


OUTLOOK = {
    "modeRecord": {"wins": 3, "losses": 0, "ties": 0},
    "playoffClinchType": "PLAYOFFS",
    "playoffPct": 1.0,
}

PASSER, RIVAL, RUNNER, WAIVED, UNCLAIMED = 101, 102, 103, 104, 105


def held(player_id: int, slot: int) -> dict[str, Any]:
    return {"playerId": player_id, "lineupSlotId": slot, "status": "NORMAL"}


LEAGUE_FACTS = [
    *kept("settings", {0: SETTINGS}),
    *kept("status", {0: STATUS}),
    *kept("team", {1: team(1) | {"currentSimulationResults": OUTLOOK}, 2: team(2)}),
    *kept("managers", {1: ["Pat Smith"], 2: []}),
    *kept("roster", {1: [held(PASSER, 0), held(RUNNER, 20)], 2: [held(RIVAL, 0)]}),
    *kept(
        "locks",
        {
            1: {"lineupLocked": [RUNNER], "rosterLocked": [RUNNER], "tradeLocked": []},
            2: {"lineupLocked": [], "rosterLocked": [], "tradeLocked": []},
        },
    ),
    *kept(
        "waiver", {WAIVED: {"status": "WAIVERS", "waiverProcessDate": 1797408000000}}
    ),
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
    "NFL headlines",
    "NFL transactions",
    "waivers",
    "player figures",
    "rosters",
    "league settings",
    "standings",
    "outstanding transactions",
    "transaction history",
    "league activity feed",
    "fantasy schedule",
    "official inactives",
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
GAME = {
    "id": 11,
    "scoringPeriodId": 2,
    "homeProTeamId": 1,
    "awayProTeamId": 2,
    "date": int(KICKOFF.timestamp() * 1000),
    "startTimeTBD": False,
    "validForLocking": True,
}
NFL_FACTS = [
    Fact("nfl_schedule", (SEASON, kind, record["id"]), (json.dumps(record),))
    for kind, record in (
        (NFL_CLUB, {"id": 1, "abbrev": "Atl", "byeWeek": 5}),
        (NFL_CLUB, {"id": 2, "abbrev": "Buf", "byeWeek": 7}),
        (NFL_GAME, GAME),
    )
]


def projected(player_id: int, week: int, receptions: float) -> Fact:
    stats = json.dumps({str(RECEPTIONS): receptions})
    return Fact("projections", (SEASON, player_id, "week", week), (stats,))


def result(player_id: int, week: int, receptions: float | None) -> Fact:
    """What he did in a week, and no stats for one he sat out."""
    stats = {} if receptions is None else {str(RECEPTIONS): receptions}
    return Fact("results", (SEASON, player_id, week), (json.dumps(stats),))


PLAYER_FACTS = [
    *(
        Fact(
            "players",
            (SEASON, player_id),
            (f"Player {player_id}", club, position, "[0, 20]", "ACTIVE", None),
        )
        for player_id, club, position in (
            (PASSER, 1, 1),
            (RIVAL, 2, 1),
            (RUNNER, 1, 2),
            (WAIVED, 2, 1),
            (UNCLAIMED, 2, 1),
        )
    ),
    projected(PASSER, 1, 10.0),
    projected(PASSER, 2, 12.0),
    projected(PASSER, 3, 14.0),
    projected(RIVAL, 2, 11.0),
    projected(RUNNER, 2, 8.0),
    projected(UNCLAIMED, 3, 9.0),
    result(PASSER, 1, 20.0),
    result(PASSER, 2, 3.0),
]


def read_matchups(history: SqliteHistory, at: datetime = READ_AT) -> None:
    scope = {"league_id": LEAGUE_ID, "matchup_period": 2}
    read(history, MATCHUPS, scope, MATCHUP_FACTS, at)


def read_template(history: SqliteHistory, at: datetime = READ_AT) -> None:
    read(history, TEMPLATE, {"scoring_period": 2}, [*NFL_FACTS, *PLAYER_FACTS], at)


def ranked(*headline_ids: int) -> list[Fact]:
    stories = [
        Headline(
            headline_id=one,
            headline=f"Story {one}",
            description=None,
            published_at=READ_AT,
            clubs=("ARI",),
            athletes=(TaggedAthlete(PASSER, "Passer"),),
        )
        for one in headline_ids
    ]
    return [
        Fact("headline_rankings", (SEASON,), (json.dumps(headline_ids),)),
        *(
            Fact(
                "headlines",
                (SEASON, story.headline_id),
                (json.dumps(headline_record(story)),),
            )
            for story in stories
        ),
    ]


def filed(day: str, club_id: int, *moves: str) -> Fact:
    return Fact(
        "nfl_transactions", (SEASON, day, club_id), (f"C{club_id}", " ".join(moves))
    )


def out(week: int, club: str, *players: list[str]) -> Fact:
    return Fact("inactives", (SEASON, week, club), (json.dumps(players),))


def read_headlines(history: SqliteHistory, at: datetime) -> None:
    read(history, HEADLINES, {}, ranked(9, 4), at)


def read_moves(history: SqliteHistory, at: datetime) -> None:
    read(history, NFL_TRANSACTIONS, {}, [filed("2026-12-18", 2, "Waived a man.")], at)


def looked_for_inactives(
    history: SqliteHistory, at: datetime = READ_AT, outcome: Outcome = "not_due"
) -> None:
    """An attempt that read no lists."""
    history.record_attempt(
        source=INACTIVES,
        started_at=at.timestamp() - 1,
        finished_at=at.timestamp(),
        outcome=outcome,
    )


BESIDE_THE_LEAGUE: dict[tuple[str, ...], Callable[[SqliteHistory, datetime], None]] = {
    ("league activity feed",): lambda history, at: read_activity(history, {}, at),
    ("fantasy schedule",): read_matchups,
    ("NFL schedule", "player figures"): read_template,
    ("official inactives",): looked_for_inactives,
}
"""How each dataset read every poll, but not by the league's own read, is read."""

LESS_OFTEN: dict[str, tuple[Callable[[SqliteHistory, datetime], None], int]] = {
    "NFL headlines": (read_headlines, HEADLINES_EVERY),
    "NFL transactions": (read_moves, NFL_TRANSACTIONS_EVERY),
}
"""How each dataset read less often than every poll is read, and how often."""


def read_beside_the_league(
    history: SqliteHistory,
    at: datetime = READ_AT,
    *,
    but: tuple[str, ...] = (),
) -> None:
    for datasets, again in BESIDE_THE_LEAGUE.items():
        if datasets != but:
            again(history, at)
    for again, _ in LESS_OFTEN.values():
        again(history, at)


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


def test_a_live_game_kept_after_a_poll_leaves_the_reference_on_that_poll(
    history: SqliteHistory,
) -> None:
    """The season odds are prepared for one attempt and shown for the same one."""
    before = _recorded([], history, INSTALLATION, now=READ_AT)
    read_at = READ_AT.timestamp()
    history.record_attempt(
        source=LIVE, started_at=read_at, finished_at=read_at, outcome="read"
    )
    after = _recorded([], history, INSTALLATION, now=READ_AT)

    assert after.attempt == before.attempt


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


def test_a_part_of_the_league_s_read_that_keeps_failing_is_dated_by_its_own(
    history: SqliteHistory,
) -> None:
    later = READ_AT + timedelta(seconds=2 * POLL_INTERVAL + 1)
    failed = {"waivers": "transport", "rosters": "transport"}
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2, "failed": failed}
    read(history, LEAGUE, scope, [], later, failed=True)
    for again in BESIDE_THE_LEAGUE.values():
        again(history, later)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=later)

    assert kept_now.league is not None and kept_now.rosters is not None
    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        (dataset, READ_AT) for dataset in ("waivers", "rosters")
    ]


def test_a_roster_kept_before_its_locks_were_is_not_shown_as_unlocked(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    unlocked = [fact for fact in LEAGUE_FACTS if fact.key[2] != "locks"]
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 2}, unlocked)
    read_beside_the_league(history)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert kept_now.figures is not None and kept_now.rosters is None
    assert [(note.dataset, note.retrieved_at) for note in notes] == [("rosters", None)]


def test_a_league_the_recorder_has_not_read_lately_says_when_it_was_read(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []
    later = READ_AT + timedelta(seconds=2 * POLL_INTERVAL + 1)

    assert _recorded(notes, history, INSTALLATION, now=later).league is not None
    assert notes == [
        SourceNote(
            dataset,
            "the recorder has not read it since",
            retrieved_at=READ_AT,
        )
        for dataset in ALL
        if dataset not in LESS_OFTEN
    ]


def test_a_league_the_recorder_last_read_over_a_day_ago_is_not_shown(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []
    later = READ_AT + timedelta(seconds=RECORDED_LIMIT + 1)

    assert _recorded(notes, history, INSTALLATION, now=later).league is None
    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        (dataset, None) for dataset in ALL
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
    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        (dataset, None) for dataset in ALL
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
    read_beside_the_league(history, but=("league activity feed",))
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert kept_now.history is not None and kept_now.feed is None
    assert notes == [
        SourceNote(
            "league activity feed",
            "the recorder has not read it yet",
        )
    ]


@pytest.mark.parametrize("stopped", BESIDE_THE_LEAGUE)
def test_a_dataset_the_recorder_stopped_reading_is_dated_by_its_own_read(
    history: SqliteHistory, stopped: tuple[str, ...]
) -> None:
    later = READ_AT + timedelta(seconds=2 * POLL_INTERVAL + 1)
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2}
    read(history, LEAGUE, scope, LEAGUE_FACTS, later)
    read_beside_the_league(history, later, but=stopped)
    notes: list[SourceNote] = []

    _recorded(notes, history, INSTALLATION, now=later)

    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        (dataset, READ_AT) for dataset in stopped
    ]


def test_a_feed_last_read_over_a_day_ago_is_not_shown(history: SqliteHistory) -> None:
    later = READ_AT + timedelta(seconds=RECORDED_LIMIT + 1)
    scope = {"league_id": LEAGUE_ID, "scoring_period": 2}
    read(history, LEAGUE, scope, LEAGUE_FACTS, later)
    read_beside_the_league(history, later, but=("league activity feed",))
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=later)

    assert kept_now.league is not None and kept_now.feed is None
    assert [(note.dataset, note.retrieved_at) for note in notes] == [
        ("league activity feed", None)
    ]


@pytest.mark.parametrize("dataset", LESS_OFTEN)
def test_news_is_current_for_as_long_as_the_recorder_reads_it_that_seldom(
    history: SqliteHistory, dataset: str
) -> None:
    _, every = LESS_OFTEN[dataset]

    def noted(after: float) -> list[datetime | None]:
        notes: list[SourceNote] = []
        now = READ_AT + timedelta(seconds=after)
        _recorded(notes, history, INSTALLATION, now=now)
        return [note.retrieved_at for note in notes if note.dataset == dataset]

    assert noted(2 * every) == []
    assert noted(2 * every + 1) == [READ_AT]


def test_the_headlines_and_moves_are_what_the_recorder_kept(
    history: SqliteHistory,
) -> None:
    read(history, HEADLINES, {}, ranked(4, 9, 7))
    read(
        history,
        NFL_TRANSACTIONS,
        {},
        [
            filed("2026-12-18", 1, "Signed QB A Man."),
            filed("2026-12-18", 2, "Waived a man.", "Signed WR A Man."),
            filed("2026-12-12", 2, "Released K A Man."),
            filed("2026-12-11", 2, "Released a man eight days ago."),
        ],
    )
    no_league = Installation(season=SEASON, league_id=LEAGUE_ID + 1, team_id=1)

    for installation in (INSTALLATION, no_league):
        kept_now = _recorded([], history, installation, now=READ_AT)

        assert kept_now.headlines is not None and kept_now.nfl_moves is not None
        assert [one.headline for one in kept_now.headlines] == [
            "Story 4",
            "Story 9",
            "Story 7",
        ]
        assert [
            (one.day.isoformat(), one.club, one.moves) for one in kept_now.nfl_moves
        ] == [
            ("2026-12-18", "C1", ("Signed QB A Man.",)),
            ("2026-12-18", "C2", ("Waived a man.", "Signed WR A Man.")),
            ("2026-12-12", "C2", ("Released K A Man.",)),
        ]


@pytest.mark.parametrize("outcome", ["not_due", "failed"])
def test_a_week_s_inactive_lists_stand_whatever_came_of_the_latest_look(
    history: SqliteHistory, outcome: Outcome
) -> None:
    """The lists of a week's first game are days old when its last kicks off."""
    thursday = READ_AT - timedelta(days=3)
    first, corrected = ["A Man", "WR"], ["Another Man", "RB"]
    read(history, INACTIVES, {"weeks": [2]}, [out(2, "C1", first)], thursday)
    lists = [out(2, "C1", first, corrected), out(1, "C2", first)]
    read(history, INACTIVES, {"weeks": [2]}, lists, thursday)
    looked_for_inactives(history, outcome=outcome)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert notes == []
    assert kept_now.inactives == Inactives(
        {"C1": [first, corrected]}, unreadable=outcome == "failed"
    )


def test_an_inactive_list_that_could_not_be_read_is_told_from_none_published(
    history: SqliteHistory,
) -> None:
    scope = {"weeks": [2], "failed": {"article published today": "unreadable"}}
    read(history, INACTIVES, scope, [out(2, "C1", ["A Man", "WR"])], failed=True)

    kept_now = _recorded([], history, INSTALLATION, now=READ_AT)

    assert kept_now.inactives == Inactives({"C1": [["A Man", "WR"]]}, unreadable=True)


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


def test_an_nfl_schedule_that_keeps_failing_is_dated_by_the_last_one_read(
    history: SqliteHistory,
) -> None:
    later = READ_AT + timedelta(seconds=2 * POLL_INTERVAL + 1)
    scope = {"scoring_period": 2, "failed": {"NFL schedule": "transport"}}
    read(history, TEMPLATE, scope, [], later, failed=True)
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=later)

    assert kept_now.nfl is not None
    assert [n.retrieved_at for n in notes if n.dataset == "NFL schedule"] == [READ_AT]


def test_the_matchups_keep_the_period_they_were_read_in(
    history: SqliteHistory,
) -> None:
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
    facts = [
        Fact(fact.table, (SEASON + 1, *fact.key[1:]), fact.values)
        for fact in LEAGUE_FACTS
    ]
    scope = {"league_id": LEAGUE_ID, "scoring_period": 1}
    read(history, LEAGUE, scope, facts, season=SEASON + 1)
    notes: list[SourceNote] = []
    rolled = Installation(season=SEASON + 1, league_id=LEAGUE_ID, team_id=1)

    kept_now = _recorded(notes, history, rolled, now=READ_AT)

    assert kept_now.league is not None
    assert (kept_now.schedule, kept_now.feed, kept_now.nfl) == (None, None, None)
    assert (kept_now.figures, kept_now.rosters) == (None, None)
    assert {note.dataset for note in notes} == {
        "fantasy schedule",
        "league activity feed",
        "NFL schedule",
        "player figures",
        "rosters",
        "NFL headlines",
        "NFL transactions",
    }


def test_the_rosters_and_figures_are_what_the_recorder_kept(
    history: SqliteHistory,
) -> None:
    notes: list[SourceNote] = []

    kept_now = _recorded(notes, history, INSTALLATION, now=READ_AT)

    assert notes == []
    assert kept_now.figures is not None and kept_now.rosters is not None
    yours, theirs = kept_now.rosters
    assert [entry.player.player_id for entry in theirs.entries] == [RIVAL]
    passer, runner = yours.entries
    assert (passer.lineup_slot_id, runner.lineup_slot_id) == (0, 20)
    assert (passer.player.lineup_locked, runner.player.lineup_locked) == (False, True)
    # His position's own rule scores the runner, at half the passer's.
    assert [
        None if line is None else line.points
        for line in (passer.projection, passer.result, runner.projection, runner.result)
    ] == [12.0, 3.0, 4.0, None]
    later = passer.player.pregame_projection(season=SEASON, scoring_period=3)
    assert later is not None and later.points == 14.0
    waived, unclaimed = kept_now.figures[WAIVED], kept_now.figures[UNCLAIMED]
    assert (waived.pool_status, waived.on_team_id) == ("WAIVERS", FREE_AGENCY)
    assert waived.waiver_clears_at == datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
    assert unclaimed.pool_status == "FREEAGENT"


def test_a_rostered_player_keeps_every_result_and_another_only_the_last_week_s(
    tmp_path: Path,
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    read(history, LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": 9}, LEAGUE_FACTS)
    read_beside_the_league(history)
    facts = [
        result(player_id, week, float(week))
        for player_id in (RIVAL, UNCLAIMED)
        for week in (1, 2, 8)
    ]
    read(history, TEMPLATE, {"scoring_period": 9}, facts)

    figures = _recorded([], history, INSTALLATION, now=READ_AT).figures

    assert figures is not None
    recent = {
        player_id: [
            line.points
            for line in figures[player_id].recent_results(
                season=SEASON, scoring_period=9
            )
        ]
        for player_id in (RIVAL, UNCLAIMED)
    }
    assert recent == {RIVAL: [8.0, 2.0, 1.0], UNCLAIMED: [8.0]}


def test_a_corrected_result_replaces_the_one_kept_before_it(
    history: SqliteHistory,
) -> None:
    corrected = [result(PASSER, 1, 21.0)]
    read(
        history,
        TEMPLATE,
        {"scoring_period": 2},
        corrected,
        READ_AT + timedelta(minutes=5),
    )

    figures = _recorded([], history, INSTALLATION, now=READ_AT).figures

    assert figures is not None
    line = figures[PASSER].weekly_result(season=SEASON, scoring_period=1)
    assert line is not None and line.points == 21.0


def test_a_projection_is_dated_by_the_read_that_replaced_a_different_one(
    history: SqliteHistory,
) -> None:
    def moved(since: datetime | None, *, at: int) -> dict[int, datetime]:
        kept_now = _recorded([], history, INSTALLATION, now=READ_AT)
        assert kept_now.league is not None and kept_now.figures is not None
        return projections_moved(
            history,
            season=SEASON,
            league=kept_now.league,
            players=kept_now.figures.values(),
            since=since,
            at=at,
        )

    before = history.latest_attempt()
    assert before is not None
    assert moved(None, at=before.attempt_id) == {}
    later = READ_AT + timedelta(minutes=5)
    # A stat no rule scores moves the runner's line and not his points.
    unscored = json.dumps({str(RECEPTIONS): 8.0, "23": 11.0})
    facts = [
        projected(PASSER, 2, 13.0),
        Fact("projections", (SEASON, RUNNER, "week", 2), (unscored,)),
    ]
    read(history, TEMPLATE, {"scoring_period": 2}, facts, later)

    after = history.latest_attempt()
    assert after is not None
    assert moved(READ_AT, at=after.attempt_id) == {PASSER: later}
    assert moved(later, at=after.attempt_id) == {}
    assert moved(READ_AT, at=before.attempt_id) == {}


def test_matchups_are_behind_until_the_read_that_follows_the_league_s(
    history: SqliteHistory,
) -> None:
    def behind() -> bool:
        return _recorded([], history, INSTALLATION, now=READ_AT).matchups_behind

    read_matchups(history)
    assert not behind()
    at = READ_AT.timestamp()
    history.record_attempt(
        source=LEAGUE, started_at=at, finished_at=at, outcome="failed"
    )
    assert behind()
    history.record_attempt(
        source=MATCHUPS, started_at=at, finished_at=at, outcome="failed"
    )
    assert behind()
    read_matchups(history)
    assert not behind()
