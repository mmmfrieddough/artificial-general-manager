"""What the slot move tool would send, and what it names when it comes back."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from espn_fantasy_mcp.writes import WRITE_MODE_VARIABLE
from fantasy_state import LEAGUE, MATCHUPS, open_history_store, read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    KANSAS_CITY,
    LEAGUE_ID,
    NFL_BODY,
    SEASON,
    SWID,
    TEAM_ID,
    install,
    league_body,
    named_players_body,
    roster_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

RUNNING_BACK = 2
BENCH = 20
INJURED_RESERVE = 21
PERIOD = 5

LEAGUE_BODY = league_body(
    scoring_period=PERIOD, lineup_slot_counts={"0": 1, "2": 1, "20": 5, "21": 1}
)

STARTING_BACK = 400
BENCHED_BACK = 401
RESERVED_BACK = 402
FILED = "bb95c842-0000-0000-0000-000000000000"

UNNAMED = 22
"""A slot ESPN defines and `LINEUP_SLOT_NAMES` does not name."""


ROSTER_BODY = roster_body(
    {
        STARTING_BACK: RUNNING_BACK,
        BENCHED_BACK: BENCH,
        RESERVED_BACK: INJURED_RESERVE,
    }
)

PLAYERS_BODY = named_players_body(
    {
        STARTING_BACK: ("Sol Starter", 2, KANSAS_CITY),
        BENCHED_BACK: ("Ben Benched", 2, KANSAS_CITY),
        RESERVED_BACK: ("Rex Reserved", 2, KANSAS_CITY),
    }
)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")


def answering(
    write: httpx.Response, league: dict[str, Any] = LEAGUE_BODY
) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return write
        view = request.url.params.get("view")
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        if view == "mRoster":
            return httpx.Response(200, json=ROSTER_BODY)
        if view == "kona_player_info":
            return httpx.Response(200, json=PLAYERS_BODY)
        return httpx.Response(200, json=league)

    return handler


def accepted() -> MockHandler:
    return answering(httpx.Response(200, json={"id": FILED, "type": "ROSTER"}))


def move(handler: MockHandler, *moves: dict[str, Any]) -> CallToolResult:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1, burst_requests=100),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    result = anyio.run(
        build_server(connect).call_tool, "espn_move_players", {"moves": list(moves)}
    )
    assert isinstance(result, CallToolResult)
    return result


def structured(handler: MockHandler, *moves: dict[str, Any]) -> Any:
    result = move(handler, *moves)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_agent_names_slots_rather_than_the_ids_espn_numbers_them_by() -> None:
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    result = structured(
        recording,
        {"player_id": BENCHED_BACK, "slot": "RB"},
        {"player_id": STARTING_BACK, "slot": "Bench"},
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert submitted.url.path.endswith(
        f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}/transactions/"
    )
    assert result == {
        "outcome": "accepted",
        "moves": [
            {
                "player_id": BENCHED_BACK,
                "name": "Ben Benched",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "Bench",
                "to_slot": "RB",
            },
            {
                "player_id": STARTING_BACK,
                "name": "Sol Starter",
                "position": "RB",
                "pro_team": "KC",
                "from_slot": "RB",
                "to_slot": "Bench",
            },
        ],
        "transaction_id": FILED,
        "reason": None,
        "detail": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_change_espn_took_is_reported_taken_when_its_players_cannot_be_named() -> (
    None
):
    # The names are read after the write has gone, and an error there would
    # read as a write that failed, which the agent answers by sending it again.
    write = accepted()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("view") == "kona_player_info":
            return httpx.Response(500)
        return write(request)

    result = structured(handler, {"player_id": STARTING_BACK, "slot": "Bench"})

    assert (result["outcome"], result["transaction_id"]) == ("accepted", FILED)
    assert [(move["player_id"], move["name"]) for move in result["moves"]] == [
        (STARTING_BACK, None)
    ]


def test_a_write_this_installation_never_permitted_is_not_reported_as_one_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    result = structured(handler, {"player_id": STARTING_BACK, "slot": "Bench"})

    assert result == {
        "outcome": "not_submitted",
        "moves": [],
        "transaction_id": None,
        "reason": "disabled",
        "detail": None,
    }


def test_the_member_espn_files_the_change_under_is_the_installed_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    monkeypatch.setenv(WRITE_MODE_VARIABLE, "enabled")
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    structured(recording, {"player_id": STARTING_BACK, "slot": "Bench"})

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert json.loads(submitted.content)["memberId"] == SWID


@pytest.mark.usefixtures("configured")
def test_a_swap_through_injured_reserve_goes_as_one_transaction() -> None:
    seen: list[httpx.Request] = []
    write = accepted()

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    structured(
        recording,
        {"player_id": BENCHED_BACK, "slot": "IR"},
        {"player_id": RESERVED_BACK, "slot": "Bench"},
    )

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert [
        (item["playerId"], item["fromLineupSlotId"], item["toLineupSlotId"])
        for item in json.loads(submitted.content)["items"]
    ] == [
        (BENCHED_BACK, BENCH, INJURED_RESERVE),
        (RESERVED_BACK, INJURED_RESERVE, BENCH),
    ]


@pytest.mark.usefixtures("configured")
def test_a_move_to_a_slot_the_league_does_not_field_is_refused_before_sending() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="fields no TE"):
        move(handler, {"player_id": BENCHED_BACK, "slot": "TE"})


@pytest.mark.usefixtures("configured")
def test_a_player_sent_to_two_slots_is_refused_rather_than_resolved_to_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    with pytest.raises(ToolError, match="moved twice"):
        move(
            handler,
            {"player_id": BENCHED_BACK, "slot": "IR"},
            {"player_id": BENCHED_BACK, "slot": "RB"},
        )


@pytest.mark.usefixtures("configured")
def test_a_slot_with_no_name_is_reached_by_the_spelling_the_roster_shows() -> None:
    seen: list[httpx.Request] = []
    write = answering(
        httpx.Response(200, json={"id": FILED, "type": "ROSTER"}),
        league=league_body(
            scoring_period=PERIOD,
            lineup_slot_counts={"0": 1, "2": 1, "20": 5, "21": 1, str(UNNAMED): 1},
        ),
    )

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return write(request)

    structured(recording, {"player_id": BENCHED_BACK, "slot": f"slot {UNNAMED}"})

    (submitted,) = [request for request in seen if request.method == "POST"]
    assert [
        item["toLineupSlotId"] for item in json.loads(submitted.content)["items"]
    ] == [UNNAMED]


@pytest.mark.usefixtures("configured")
def test_a_change_with_nothing_to_move_answers_that_it_is_already_set() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            raise AssertionError("a write left the process")
        return accepted()(request)

    result = structured(handler)

    assert (result["outcome"], result["reason"]) == ("not_submitted", "already_set")


STATE_VIEWS = [
    "mSettings",
    "mTeam",
    "mStandings",
    "mTransactions2",
    "mPendingTransactions",
]
"""The one read of the league the history keeps every poll."""


MATCHUP = {
    "id": 3,
    "matchupPeriodId": 4,
    "home": {"teamId": TEAM_ID, "totalPoints": 0.0, "totalProjectedPointsLive": 97.5},
    "winner": "UNDECIDED",
}


def read_back(write: MockHandler) -> MockHandler:
    """`write`, with the league reads the history keeps answered too, as they
    stand once the move is filed."""

    def handler(request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        if views == STATE_VIEWS:
            team = {"id": TEAM_ID, "name": "Synthetic", "waiverRank": 1, "owners": []}
            filed = {"id": FILED, "type": "ROSTER", "teamId": TEAM_ID, "items": []}
            return httpx.Response(
                200, json={**LEAGUE_BODY, "teams": [team], "transactions": [filed]}
            )
        if views == ["mMatchup"]:
            entries = {"teams": [{"id": TEAM_ID, "roster": {"entries": []}}]}
            return httpx.Response(200, json=entries)
        if views == ["mMatchupScore"]:
            return httpx.Response(200, json={**LEAGUE_BODY, "schedule": [MATCHUP]})
        return write(request)

    return handler


def kept(tmp_path: Path, source: str, kind: str) -> dict[object, object] | None:
    """The records of one kind the history keeps as of the source's latest
    read, or nothing where it has made none."""
    path = tmp_path / "history.sqlite3"
    if not path.exists():
        return None
    history = open_history_store(path, readonly=True)
    try:
        read = history.last_kept(source=source, season=SEASON, at=1_000_000)
        if read is None:
            return None
        return history.league_state(
            season=SEASON, league_id=LEAGUE_ID, kind=kind, at=read.attempt_id
        )
    finally:
        history.close()


@pytest.mark.usefixtures("configured")
def test_a_move_espn_accepts_reaches_the_history_as_it_lands(tmp_path: Path) -> None:
    structured(read_back(accepted()), {"player_id": BENCHED_BACK, "slot": "RB"})

    moves = kept(tmp_path, LEAGUE, "transaction")
    assert moves is not None and FILED in moves
    assert kept(tmp_path, MATCHUPS, "matchup") == {3: MATCHUP}


@pytest.mark.usefixtures("configured")
def test_a_move_espn_refuses_reads_nothing_back(tmp_path: Path) -> None:
    refused = answering(httpx.Response(409, json={"messages": ["refused"]}))

    move(read_back(refused), {"player_id": BENCHED_BACK, "slot": "RB"})

    assert kept(tmp_path, LEAGUE, "transaction") is None


@pytest.mark.usefixtures("configured")
def test_a_read_back_that_fails_leaves_a_move_espn_accepted_accepted(
    tmp_path: Path,
) -> None:
    def unexpected(request: httpx.Request) -> httpx.Response:
        if request.url.params.get_list("view") == STATE_VIEWS:
            # A status ESPN sends without its first period.
            status = {**LEAGUE_BODY["status"], "firstScoringPeriod": None}
            team = {"id": TEAM_ID, "name": "Synthetic", "waiverRank": 1}
            return httpx.Response(
                200, json={**LEAGUE_BODY, "status": status, "teams": [team]}
            )
        return accepted()(request)

    result = structured(unexpected, {"player_id": BENCHED_BACK, "slot": "RB"})

    assert result["outcome"] == "accepted"
    assert kept(tmp_path, LEAGUE, "transaction") is None
