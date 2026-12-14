"""What the league's activity could be reported as on the way to the agent: an
outcome read off a status that never advances, a history read from one week or
bounded from the wrong end, a bid in a league that takes none, a drop reported
as an add, and a player named by nothing but his id.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    DETROIT,
    KANSAS_CITY,
    MEMBERS,
    NFL_BODY,
    SWID,
    TEAM_ID,
    install,
    league_body,
    named_players_body,
)

CURRENT_WEEK = 5
COUNTERPARTY = 7
THIRD_TEAM = 2
ADDED = 4372016
DROPPED = 5081335
TRADED = 3116385
ELSEWHERE = 4241457

PLAYERS_BODY = named_players_body(
    {
        ADDED: ("Avery Added", 3, KANSAS_CITY),
        DROPPED: ("Drew Dropped", 2, DETROIT),
        TRADED: ("Tate Traded", 2, DETROIT),
        ELSEWHERE: ("Ellis Elsewhere", 4, KANSAS_CITY),
    }
)

PROCESSOR = "NightlyLeagueUpdateTaskProcessor"

DRAFTED_AT = datetime(2026, 8, 30, 23, 0, tzinfo=UTC)
CLAIM_FILED = datetime(2026, 10, 7, 14, 30, tzinfo=UTC)
OFFER_FILED = datetime(2026, 10, 8, 9, 15, tzinfo=UTC)
OFFER_ANSWERED = datetime(2026, 10, 8, 9, 40, tzinfo=UTC)
VETOED_AT = datetime(2026, 10, 8, 18, 5, tzinfo=UTC)
REVIEW_ENDS = datetime(2026, 10, 9, 9, 40, tzinfo=UTC)
OFFER_LAPSES = datetime(2026, 10, 10, 9, 15, tzinfo=UTC)
ADDED_AT = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
CLAIM_RUNS = datetime(2026, 10, 14, 7, 0, tzinfo=UTC)

SLOTS = {"0": 1, "2": 2, "16": 1, "20": 7}
BENCH = 20
RUNNING_BACK = 2


def team_body(team_id: int) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": "SAM",
        "name": f"Team {team_id}",
        "owners": [SWID],
        "playoffSeed": team_id,
        "divisionId": 0,
        "waiverRank": team_id,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 1,
                "losses": 1,
                "ties": 0,
                "pointsFor": 1.0,
                "pointsAgainst": 1.0,
                "gamesBack": 0.0,
                "streakType": "WIN",
                "streakLength": 1,
            },
        },
    }


TEAMS_BODY: dict[str, Any] = {
    "teams": [team_body(team_id) for team_id in (TEAM_ID, COUNTERPARTY, THIRD_TEAM)],
    "members": MEMBERS,
}


def epoch(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def item(
    player_id: int,
    action: str,
    *,
    sender: int,
    receiver: int,
    from_slot: int = -1,
    to_slot: int = -1,
) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "type": action,
        "fromTeamId": sender,
        "toTeamId": receiver,
        "fromLineupSlotId": from_slot,
        "toLineupSlotId": to_slot,
    }


def record(
    transaction_id: str,
    stage: str,
    *,
    at: datetime,
    status: str | None = "EXECUTED",
    execution_type: str = "EXECUTE",
    team_id: int = TEAM_ID,
    member: str | None = SWID,
    period: int = CURRENT_WEEK,
    related: str | None = None,
    processed: datetime | None = None,
    items: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """One `mTransactions2` record. An acceptance carries no status key at
    all, a draft pick no member, and a record ESPN's own job wrote names the
    job where the member goes."""
    body: dict[str, Any] = {
        "id": transaction_id,
        "type": stage,
        "executionType": execution_type,
        "teamId": team_id,
        "scoringPeriodId": period,
        # Zero is what every record carries in a league that takes no bids.
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": epoch(at),
        "items": items or [],
    }
    if status is not None:
        body["status"] = status
    if member is not None:
        body["memberId"] = member
    if related is not None:
        body["relatedTransactionId"] = related
    if processed is not None:
        body["processDate"] = epoch(processed)
    return body | extra


CLAIM_ITEMS = [
    item(ADDED, "ADD", sender=0, receiver=TEAM_ID),
    item(DROPPED, "DROP", sender=TEAM_ID, receiver=0),
]
SWAP = [
    item(TRADED, "TRADE", sender=TEAM_ID, receiver=COUNTERPARTY),
    item(ADDED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID),
]


def claim(*, period: int = CURRENT_WEEK) -> dict[str, Any]:
    return record(
        "claim",
        "WAIVER",
        status="PENDING",
        at=CLAIM_FILED,
        period=period,
        processed=CLAIM_RUNS,
        items=CLAIM_ITEMS,
    )


def claim_run(status: str) -> dict[str, Any]:
    """What ESPN's nightly job writes when it processes a claim."""
    return record(
        "claim-run",
        "WAIVER",
        status=status,
        execution_type="PROCESS",
        member=PROCESSOR,
        related="claim",
        at=CLAIM_RUNS,
        processed=CLAIM_RUNS,
        items=CLAIM_ITEMS,
    )


CLAIM_WITHDRAWN = record(
    "claim-cancel",
    "WAIVER",
    status="CANCELED",
    execution_type="CANCEL",
    related="claim",
    at=OFFER_ANSWERED,
)

OFFER = record(
    "offer",
    "TRADE_PROPOSAL",
    status="PENDING",
    at=OFFER_FILED,
    items=SWAP,
    expirationDate=epoch(OFFER_LAPSES),
)
ACCEPTANCE = record(
    "acceptance",
    "TRADE_ACCEPT",
    status=None,
    team_id=COUNTERPARTY,
    related="offer",
    at=OFFER_ANSWERED,
    processed=REVIEW_ENDS,
    items=SWAP,
    acceptedDate=epoch(OFFER_ANSWERED),
)
EXECUTION = record(
    "execution",
    "TRADE_ACCEPT",
    execution_type="PROCESS",
    member=PROCESSOR,
    related="offer",
    at=REVIEW_ENDS,
    processed=REVIEW_ENDS,
    items=SWAP,
)
VETO = record(
    "veto",
    "TRADE_VETO",
    team_id=THIRD_TEAM,
    related="offer",
    at=VETOED_AT,
    items=SWAP,
)
VETO_MIRROR = record(
    "veto-mirror",
    "TRADE_ACCEPT",
    status="CANCELED",
    execution_type="CANCEL",
    related="offer",
    at=VETOED_AT,
    processed=REVIEW_ENDS,
    items=SWAP,
)
DECLINE = record(
    "decline",
    "TRADE_DECLINE",
    team_id=COUNTERPARTY,
    related="offer",
    at=OFFER_ANSWERED,
    items=SWAP,
)
CANCELED_MIRROR = record(
    "offer-mirror",
    "TRADE_PROPOSAL",
    status="CANCELED",
    execution_type="CANCEL",
    related="offer",
    at=OFFER_ANSWERED,
    items=SWAP,
    expirationDate=epoch(OFFER_LAPSES),
)
LAPSED_AT = datetime(2026, 10, 10, 9, 16, tzinfo=UTC)
LAPSE = record(
    "offer-lapse",
    "TRADE_PROPOSAL",
    status="CANCELED",
    execution_type="CANCEL",
    member="TradeTaskProcessor",
    related="offer",
    at=LAPSED_AT,
    items=SWAP,
    expirationDate=epoch(OFFER_LAPSES),
)


def added(transaction_id: str, *, at: datetime, period: int) -> dict[str, Any]:
    return record(
        transaction_id,
        "FREEAGENT",
        at=at,
        period=period,
        team_id=THIRD_TEAM,
        items=[item(ELSEWHERE, "ADD", sender=0, receiver=THIRD_TEAM)],
    )


@dataclass
class Espn:
    """The league as these tools read it: its history by week, what is
    outstanding, and every request that reached it."""

    history: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
    pending: list[dict[str, Any]] = field(default_factory=list)
    feed: list[dict[str, Any]] = field(default_factory=list)
    """The activity feed's topics, newest first."""
    uses_budget: bool = False
    seen: list[httpx.Request] = field(default_factory=list)

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        view = request.url.params.get("view")
        if view == "mSettings":
            return httpx.Response(
                200,
                json=league_body(
                    scoring_period=CURRENT_WEEK,
                    lineup_slot_counts=SLOTS,
                    uses_budget=self.uses_budget,
                ),
            )
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        if view == "mPendingTransactions":
            return httpx.Response(200, json={"pendingTransactions": self.pending})
        if view == "kona_league_communication":
            page = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
            start = page["offset"]
            topics = self.feed[start : start + page["limit"]]
            return httpx.Response(200, json={"topics": topics})
        assert view == "mTransactions2", view
        period = int(request.url.params["scoringPeriodId"])
        return httpx.Response(200, json={"transactions": self.history.get(period, [])})

    def weeks_read(self) -> list[int]:
        return [
            int(request.url.params["scoringPeriodId"])
            for request in self.seen
            if request.url.params.get("view") == "mTransactions2"
        ]

    def players_asked_for(self) -> list[list[int]]:
        return [
            json.loads(request.headers["X-Fantasy-Filter"])["players"]["filterIds"][
                "value"
            ]
            for request in self.seen
            if request.url.params.get("view") == "kona_player_info"
        ]

    def call(self, tool: str, **arguments: Any) -> CallToolResult:
        def connect() -> EspnHttpClient:
            return EspnHttpClient(
                credentials=read_credentials,
                # Reading back week by week makes more requests than the
                # default burst, and the wait between them would be real.
                policy=TransportPolicy(max_attempts=1, burst_requests=100),
                transport=httpx.MockTransport(self.answer),
                telemetry=lambda record: None,
            )

        result = anyio.run(build_server(connect).call_tool, tool, arguments)
        assert isinstance(result, CallToolResult)
        return result

    def result(self, tool: str, **arguments: Any) -> Any:
        result = self.call(tool, **arguments)
        assert not result.is_error, result.content
        return result.structured_content["result"]


@pytest.fixture(autouse=True)
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def activity(history: dict[int, list[dict[str, Any]]], **arguments: Any) -> Any:
    return Espn(history=history).result("espn_get_league_activity", **arguments)


@pytest.mark.parametrize(
    ("records", "expected"),
    [
        pytest.param(
            [claim()],
            ("claim", "waiver_claim", "pending", None, None, stamp(CLAIM_RUNS)),
            id="claim-pending",
        ),
        pytest.param(
            [claim(), claim_run("EXECUTED")],
            ("claim", "waiver_claim", "granted", None, stamp(CLAIM_RUNS), None),
            id="claim-granted",
        ),
        pytest.param(
            [claim(), claim_run("FAILED_ROSTERLOCK")],
            (
                "claim",
                "waiver_claim",
                "failed",
                "FAILED_ROSTERLOCK",
                stamp(CLAIM_RUNS),
                None,
            ),
            id="claim-failed",
        ),
        pytest.param(
            [claim(), CLAIM_WITHDRAWN],
            ("claim", "waiver_claim", "canceled", None, stamp(OFFER_ANSWERED), None),
            id="claim-canceled",
        ),
        pytest.param(
            [OFFER],
            ("offer", "trade", "pending", None, None, None),
            id="trade-pending",
        ),
        pytest.param(
            [OFFER, ACCEPTANCE],
            ("offer", "trade", "accepted", None, None, stamp(REVIEW_ENDS)),
            id="trade-accepted",
        ),
        pytest.param(
            [OFFER, ACCEPTANCE, EXECUTION],
            ("offer", "trade", "executed", None, stamp(REVIEW_ENDS), None),
            id="trade-executed",
        ),
        pytest.param(
            [OFFER, ACCEPTANCE, VETO],
            ("offer", "trade", "accepted", None, None, stamp(REVIEW_ENDS)),
            id="one-veto-vote-short-of-a-veto",
        ),
        pytest.param(
            [OFFER, ACCEPTANCE, VETO, VETO_MIRROR],
            ("offer", "trade", "vetoed", None, stamp(VETOED_AT), None),
            id="trade-vetoed",
        ),
        pytest.param(
            [OFFER, DECLINE],
            ("offer", "trade", "declined", None, stamp(OFFER_ANSWERED), None),
            id="trade-declined",
        ),
        # A decline writes a canceled copy of the offer beside itself, which
        # alone is what a withdrawal looks like.
        pytest.param(
            [OFFER, DECLINE, CANCELED_MIRROR],
            ("offer", "trade", "declined", None, stamp(OFFER_ANSWERED), None),
            id="trade-declined-beside-its-mirror",
        ),
        pytest.param(
            [OFFER, CANCELED_MIRROR],
            ("offer", "trade", "withdrawn", None, stamp(OFFER_ANSWERED), None),
            id="trade-withdrawn",
        ),
        pytest.param(
            [OFFER, LAPSE],
            ("offer", "trade", "lapsed", None, stamp(LAPSED_AT), None),
            id="trade-lapsed",
        ),
    ],
)
def test_a_transaction_reads_as_what_became_of_it(
    records: list[dict[str, Any]], expected: tuple[Any, ...]
) -> None:
    """Resolving a transaction writes new records rather than changing it, so
    the original reads PENDING forever and the records that ended it repeat its
    players while reading EXECUTED. Taken one record at a time, that reports a
    refused trade as one that happened and a settled claim as one still to
    run."""
    rows = activity({CURRENT_WEEK: records})

    assert [
        (
            row["transaction_id"],
            row["kind"],
            row["outcome"],
            row["detail"],
            row["settled_at"],
            row["due_at"],
        )
        for row in rows
    ] == [expected]


def test_an_answer_whose_transaction_lies_in_a_week_not_read_is_still_a_row() -> None:
    # A claim filed one week runs in a later one, and reading only the later
    # week would otherwise drop the run that granted it.
    history = {3: [claim(period=3)], CURRENT_WEEK: [claim_run("EXECUTED")]}

    (unread,) = activity(history, since_week=CURRENT_WEEK)
    (read,) = activity(history, since_week=3)

    assert (unread["transaction_id"], unread["outcome"], unread["team_id"]) == (
        "claim",
        "granted",
        TEAM_ID,
    )
    assert [move["player_id"] for move in unread["moves"]] == [ADDED, DROPPED]
    # Once the claim itself is read the two are one row, filed when it was.
    assert (read["transaction_id"], read["outcome"], read["filed_at"]) == (
        "claim",
        "granted",
        stamp(CLAIM_FILED),
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({"since_week": CURRENT_WEEK}, id="since-week-past-the-offer"),
        pytest.param({"limit": 1}, id="default-read-stopping-early"),
    ],
)
def test_a_veto_vote_alone_reads_as_a_trade_still_in_review(
    arguments: dict[str, Any],
) -> None:
    """A vote carries EXECUTED for itself, and one vote ends nothing where the
    league needs more. Read alone it would report a trade that never moved a
    player as one that did."""
    history = {
        3: [filed | {"scoringPeriodId": 3} for filed in (OFFER, ACCEPTANCE)],
        CURRENT_WEEK: [VETO],
    }

    (row,) = activity(history, **arguments)

    assert (row["transaction_id"], row["kind"], row["outcome"]) == (
        "offer",
        "trade",
        "accepted",
    )
    assert row["settled_at"] is None


def weekly_adds() -> dict[int, list[dict[str, Any]]]:
    return {
        week: [
            added(
                f"add-{week}",
                at=datetime(2026, 9, 10 + week, 12, 0, tzinfo=UTC),
                period=week,
            )
        ]
        for week in (3, 4, CURRENT_WEEK)
    }


def test_the_history_is_read_back_a_week_at_a_time_until_enough_match() -> None:
    """ESPN answers one week per request, so a read of the current week alone
    answers a question about the season with this week."""
    espn = Espn(history=weekly_adds())

    rows = espn.result("espn_get_league_activity", limit=2)

    assert [row["transaction_id"] for row in rows] == ["add-5", "add-4"]
    assert espn.weeks_read() == [5, 4]

    everything = Espn(history=weekly_adds())
    rows = everything.result("espn_get_league_activity")

    assert [row["transaction_id"] for row in rows] == ["add-5", "add-4", "add-3"]
    assert everything.weeks_read() == [5, 4, 3, 2, 1]


def test_since_week_reads_back_to_that_week_and_keeps_the_newest() -> None:
    espn = Espn(history=weekly_adds())

    rows = espn.result("espn_get_league_activity", since_week=4, limit=1)

    assert [row["transaction_id"] for row in rows] == ["add-5"]
    assert espn.weeks_read() == [5, 4]

    ahead = Espn(history=weekly_adds())
    with pytest.raises(ToolError, match="no week 6"):
        ahead.call("espn_get_league_activity", since_week=CURRENT_WEEK + 1)
    assert ahead.weeks_read() == []


def test_the_newest_outcome_comes_first_and_the_bound_keeps_it() -> None:
    """A league's history runs to one record per draft pick before its first
    waiver run, so a bound taken from the other end answers a question about
    what just happened with the draft. A claim filed before an add and granted
    after it is the newer of the two."""
    week = [
        claim(),
        added("add", at=ADDED_AT, period=CURRENT_WEEK),
        claim_run("EXECUTED"),
    ]

    assert [row["transaction_id"] for row in activity({CURRENT_WEEK: week})] == [
        "claim",
        "add",
    ]
    assert [
        row["transaction_id"] for row in activity({CURRENT_WEEK: week}, limit=1)
    ] == ["claim"]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"kinds": ["trade"]}, ["offer"]),
        ({"kinds": ["waiver_claim", "add_drop"]}, ["add", "claim"]),
        # The counterparty filed nothing, and is in the trade all the same.
        ({"team_id": COUNTERPARTY}, ["offer"]),
        ({"team_id": THIRD_TEAM}, ["add"]),
        ({"player_id": DROPPED}, ["claim"]),
        ({"player_id": ADDED}, ["offer", "claim"]),
        ({"player_id": ADDED, "kinds": ["waiver_claim"]}, ["claim"]),
    ],
)
def test_each_filter_keeps_only_the_moves_it_names(
    arguments: dict[str, Any], expected: list[str]
) -> None:
    week = [claim(), OFFER, added("add", at=ADDED_AT, period=CURRENT_WEEK)]

    rows = activity({CURRENT_WEEK: week}, **arguments)

    assert [row["transaction_id"] for row in rows] == expected


LINEUP_CHANGE = record(
    "lineup",
    "ROSTER",
    at=ADDED_AT,
    items=[
        item(
            TRADED,
            "LINEUP",
            sender=0,
            receiver=0,
            from_slot=BENCH,
            to_slot=RUNNING_BACK,
        )
    ],
)
DRAFT_PICK = record(
    "pick",
    "DRAFT",
    at=DRAFTED_AT,
    member=None,
    period=1,
    items=[item(DROPPED, "DRAFT", sender=0, receiver=TEAM_ID)],
)


def test_lineup_changes_and_draft_picks_are_shown_only_when_asked_for() -> None:
    # Each files a record of its own, a draft one per pick, and either would
    # bury the adds and trades a question about the league is nearly always
    # about.
    history = {
        1: [DRAFT_PICK],
        CURRENT_WEEK: [LINEUP_CHANGE, added("add", at=CLAIM_FILED, period=5)],
    }

    assert [row["transaction_id"] for row in activity(history)] == ["add"]

    lineup, pick = activity(history, kinds=["lineup", "draft"])

    assert (lineup["kind"], lineup["outcome"]) == ("lineup", "executed")
    (move,) = lineup["moves"]
    assert (move["from_slot"], move["to_slot"]) == ("Bench", "RB")
    assert (pick["kind"], pick["outcome"]) == ("draft", "executed")
    (drafted,) = pick["moves"]
    assert (drafted["from_slot"], drafted["to_slot"]) == (None, None)


def test_the_id_an_event_names_finds_the_row_it_settled() -> None:
    # An event names the record that settled a move, such as the run that
    # granted a claim, and a row is keyed by the move it settled.
    history = {
        3: [claim(period=3)],
        4: [added("add", at=CLAIM_FILED, period=4)],
        CURRENT_WEEK: [claim_run("EXECUTED"), LINEUP_CHANGE],
    }
    espn = Espn(history=history)

    (granted,) = espn.result("espn_get_league_activity", transaction_id="claim-run")
    (lineup,) = activity(history, transaction_id="lineup")

    assert (granted["transaction_id"], granted["outcome"]) == ("claim", "granted")
    assert espn.weeks_read() == [CURRENT_WEEK]
    assert lineup["kind"] == "lineup"


def test_every_move_names_its_player_from_one_read() -> None:
    """An id alone reaches the owner as "player 4036378", and a read per id
    would spend the request budget on names."""
    espn = Espn(history={CURRENT_WEEK: [claim(), OFFER]})

    offer, filed = espn.result("espn_get_league_activity")

    assert filed["moves"] == [
        {
            "action": "ADD",
            "player_id": ADDED,
            "name": "Avery Added",
            "position": "WR",
            "pro_team": "KC",
            "from_team_id": 0,
            "from_team": None,
            "to_team_id": TEAM_ID,
            "to_team": f"Team {TEAM_ID}",
            "from_slot": None,
            "to_slot": None,
        },
        {
            "action": "DROP",
            "player_id": DROPPED,
            "name": "Drew Dropped",
            "position": "RB",
            "pro_team": "DET",
            "from_team_id": TEAM_ID,
            "from_team": f"Team {TEAM_ID}",
            "to_team_id": 0,
            "to_team": None,
            "from_slot": None,
            "to_slot": None,
        },
    ]
    assert [move["name"] for move in offer["moves"]] == ["Tate Traded", "Avery Added"]
    assert espn.players_asked_for() == [sorted({ADDED, DROPPED, TRADED})]


def test_the_owners_own_moves_are_marked_and_a_team_is_named() -> None:
    # An offer made to the owner is another team's record, and marking it as
    # the owner's own turns an offer received into one believed sent.
    received = record(
        "received",
        "TRADE_PROPOSAL",
        status="PENDING",
        team_id=COUNTERPARTY,
        at=OFFER_ANSWERED,
        items=SWAP,
    )

    theirs, ours = activity({CURRENT_WEEK: [OFFER, received]})

    assert (ours["is_yours"], ours["team_name"]) == (True, f"Team {TEAM_ID}")
    assert (theirs["is_yours"], theirs["team_name"]) == (
        False,
        f"Team {COUNTERPARTY}",
    )


PENDING = [
    claim() | {"subOrder": 1},
    record(
        "offer",
        "TRADE_PROPOSAL",
        status="PENDING",
        team_id=COUNTERPARTY,
        at=OFFER_FILED,
        items=[item(TRADED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID)],
        expirationDate=epoch(OFFER_LAPSES),
    ),
]


def test_a_drop_with_no_add_is_a_roster_move_and_not_a_lineup_change() -> None:
    lone_drop = record(
        "drop",
        "ROSTER",
        at=ADDED_AT,
        items=[item(DROPPED, "DROP", sender=TEAM_ID, receiver=0, from_slot=BENCH)],
    )
    history = {CURRENT_WEEK: [LINEUP_CHANGE, lone_drop]}

    (dropped,) = activity(history)

    assert (dropped["transaction_id"], dropped["kind"]) == ("drop", "add_drop")
    assert [row["kind"] for row in activity(history, kinds=["lineup"])] == ["lineup"]


def outstanding(*, uses_budget: bool = False) -> Any:
    return Espn(pending=PENDING, uses_budget=uses_budget).result(
        "espn_get_pending_transactions"
    )


def test_a_league_that_takes_no_bids_reports_none_rather_than_zero() -> None:
    # ESPN sends zero on every claim either way, so the amount alone reads as
    # a claim that offered nothing against one that outbid it.
    history = {CURRENT_WEEK: [claim()]}
    budgeted = Espn(history=history, uses_budget=True)

    assert [record["bid_amount"] for record in outstanding()] == [None, None]
    assert [record["bid_amount"] for record in outstanding(uses_budget=True)] == [
        0,
        0,
    ]
    assert [row["bid_amount"] for row in activity(history)] == [None]
    assert [
        row["bid_amount"] for row in budgeted.result("espn_get_league_activity")
    ] == [0]


def test_each_outstanding_record_says_when_espn_acts_on_it() -> None:
    # A claim's run and an offer's lapse are what the jobs around them are
    # timed from, and a unit slip moves every one of them silently.
    claimed, offered = outstanding()

    assert (claimed["processes_at"], claimed["expires_at"]) == (
        stamp(CLAIM_RUNS),
        None,
    )
    assert (offered["processes_at"], offered["expires_at"]) == (
        None,
        stamp(OFFER_LAPSES),
    )


def test_an_accepted_trade_reports_no_lapse() -> None:
    accepted = record(
        "accepted",
        "TRADE_ACCEPT",
        status="PENDING",
        team_id=COUNTERPARTY,
        at=OFFER_FILED,
        items=[item(TRADED, "TRADE", sender=COUNTERPARTY, receiver=TEAM_ID)],
        expirationDate=epoch(OFFER_LAPSES),
    )

    (reported,) = Espn(pending=[accepted]).result("espn_get_pending_transactions")

    assert reported["expires_at"] is None


def test_a_claim_says_where_it_stands_among_its_team_s_own() -> None:
    claimed, offered = outstanding()

    assert (claimed["claim_order"], offered["claim_order"]) == (1, None)


def test_each_outstanding_move_keeps_its_player_and_direction() -> None:
    # A claim is an add and a drop in one record, and a leg lost or reversed
    # here is a roster the agent believes it has and does not.
    claimed, offered = outstanding()

    assert (claimed["stage"], claimed["scoring_period"]) == ("WAIVER", CURRENT_WEEK)
    assert [
        (move["action"], move["name"], move["from_team"], move["to_team"])
        for move in claimed["moves"]
    ] == [
        ("ADD", "Avery Added", None, f"Team {TEAM_ID}"),
        ("DROP", "Drew Dropped", f"Team {TEAM_ID}", None),
    ]
    assert (claimed["is_yours"], offered["is_yours"]) == (True, False)
    assert offered["team_name"] == f"Team {COUNTERPARTY}"


def feed_topic(
    topic_id: str,
    message_type_id: int,
    *,
    at: datetime,
    moves: Sequence[tuple[int, int, int]] = (),
    kind: str = "ACTIVITY_TRANSACTIONS",
    author: str = SWID,
    values: tuple[int | str, int | str] | None = None,
) -> dict[str, Any]:
    """One activity feed topic: a message per player a trade moves, or one
    setting's old and new value."""
    if values is not None:
        bodies = [{"from": values[0], "to": values[1]}]
    else:
        bodies = [
            {"targetId": player, "from": sender, "to": receiver}
            for player, sender, receiver in moves
        ]
    return {
        "id": topic_id,
        "type": kind,
        "date": epoch(at),
        "messages": [
            {
                "id": f"{topic_id}-{index}",
                "messageTypeId": message_type_id,
                "date": epoch(at),
                "author": author,
            }
            | body
            for index, body in enumerate(bodies)
        ],
    }


ELSEWHERE_ACCEPTED = datetime(2026, 10, 9, 20, 0, tzinfo=UTC)
ELSEWHERE_VOTE = datetime(2026, 10, 9, 21, 0, tzinfo=UTC)
ELSEWHERE_VETOED = datetime(2026, 10, 9, 22, 0, tzinfo=UTC)
ELSEWHERE_SWAP = [
    (ELSEWHERE, THIRD_TEAM, COUNTERPARTY),
    (TRADED, COUNTERPARTY, THIRD_TEAM),
]


def test_a_trade_between_two_other_teams_takes_its_players_and_end_from_the_feed() -> (
    None
):
    """This account reads only the answers to another team's trade, which name
    nobody, and never the canceled acceptance that marks a veto. Read from them
    alone, a vetoed trade is accepted forever and moves no one."""
    history = {
        CURRENT_WEEK: [
            record(
                "their-acceptance",
                "TRADE_ACCEPT",
                status=None,
                team_id=COUNTERPARTY,
                related="their-offer",
                at=ELSEWHERE_ACCEPTED,
            ),
            record(
                "their-vote",
                "TRADE_VETO",
                team_id=TEAM_ID,
                related="their-offer",
                at=ELSEWHERE_VOTE,
            ),
        ]
    }
    feed = [
        feed_topic("vetoed", 236, at=ELSEWHERE_VETOED, moves=ELSEWHERE_SWAP),
        feed_topic(
            "accepted",
            224,
            # The feed's message lands tens of milliseconds after the record.
            at=ELSEWHERE_ACCEPTED.replace(microsecond=40_000),
            moves=ELSEWHERE_SWAP,
        ),
    ]

    (row,) = Espn(history=history, feed=feed).result("espn_get_league_activity")

    assert (row["transaction_id"], row["outcome"], row["settled_at"]) == (
        "their-offer",
        "vetoed",
        stamp(ELSEWHERE_VETOED),
    )
    assert row["accepted_at"] == stamp(ELSEWHERE_ACCEPTED)
    assert [(vote["team_id"], vote["at"]) for vote in row["veto_votes"]] == [
        (TEAM_ID, stamp(ELSEWHERE_VOTE))
    ]
    assert [
        (move["player_id"], move["from_team_id"], move["to_team_id"])
        for move in row["moves"]
    ] == ELSEWHERE_SWAP


def test_a_settings_change_is_a_row_naming_who_changed_what() -> None:
    feed = [
        feed_topic(
            "votes",
            177,
            at=ADDED_AT,
            kind="ACTIVITY_SETTINGS",
            values=(2, 1),
        )
    ]
    espn = Espn(history={CURRENT_WEEK: [claim()]}, feed=feed)

    settings, _ = espn.result("espn_get_league_activity")
    (only,) = espn.result("espn_get_league_activity", kinds=["settings"])

    assert (settings["kind"], settings["outcome"], settings["detail"]) == (
        "settings",
        "changed",
        "TRADE_SETTINGS_VOTES_REQ_CHANGE from 2 to 1",
    )
    assert (settings["team_id"], settings["is_yours"]) == (TEAM_ID, True)
    assert only["transaction_id"] == "votes"


def test_the_feed_is_not_read_where_nothing_asked_for_needs_it() -> None:
    espn = Espn(history={CURRENT_WEEK: [claim()]})

    espn.result("espn_get_league_activity", kinds=["waiver_claim"])

    assert not any(
        request.url.params.get("view") == "kona_league_communication"
        for request in espn.seen
    )
