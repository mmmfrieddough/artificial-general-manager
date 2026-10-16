"""A configured value read as a permission the installation never gave, and a
write outcome read as a different one than ESPN gave."""

from collections.abc import Callable
from typing import Literal

import httpx
import pytest
from espn_fantasy import (
    AcquisitionWriteRefusal,
    BoardWriteRefusal,
    EspnCredentials,
    LineupMove,
    LineupWriteRefusal,
    RosterMove,
    TradeItem,
    TradeWriteRefusal,
)
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp.writes import (
    WRITE_MODE_VARIABLE,
    AcquisitionWrite,
    BoardWrite,
    LineupWrite,
    TradeWrite,
    WriteMode,
    configured_write_mode,
    submit_draft_board,
    submit_lineup,
    submit_roster_move,
    submit_trade_answer,
    submit_trade_proposal,
    submit_waiver_claim,
)
from synthetic import league_body, roster_body, rosters_body

type MockHandler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ("disabled", "disabled"),
        ("dry-run", "dry_run"),
        ("enabled", "enabled"),
        ("dry_run", "disabled"),
        ("Enabled", "disabled"),
    ],
)
def test_only_a_named_mode_is_recognized(
    monkeypatch: pytest.MonkeyPatch, configured: str, expected: WriteMode
) -> None:
    monkeypatch.setenv(WRITE_MODE_VARIABLE, configured)

    assert configured_write_mode() == expected


def test_an_undeclared_variable_is_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WRITE_MODE_VARIABLE, raising=False)

    assert configured_write_mode() == "disabled"


def build_client(
    handler: MockHandler, policy: TransportPolicy | None = None
) -> EspnHttpClient:
    return EspnHttpClient(
        credentials=lambda: EspnCredentials(swid="{SWID}", espn_s2="SYNTHETIC"),
        policy=policy if policy is not None else TransportPolicy(),
        transport=httpx.MockTransport(handler),
        telemetry=lambda record: None,
    )


async def submit(handler: MockHandler, mode: WriteMode) -> BoardWrite:
    http = build_client(handler)
    try:
        return await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800, 4429205],
            mode=mode,
        )
    finally:
        await http.aclose()


def refuse(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        409,
        json={
            "messages": ["Draft is already in progress."],
            "details": [{"message": "…", "type": "DRAFT_ALREADY_INPROGRESS"}],
        },
    )


@pytest.mark.parametrize("mode", ["disabled", "dry_run"])
@pytest.mark.anyio
async def test_a_mode_short_of_enabled_sends_nothing(mode: WriteMode) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a write left the process")

    result = await submit(handler, mode)

    assert result == BoardWrite(outcome="not_submitted", board=None, reason=mode)


@pytest.mark.anyio
async def test_an_accepted_write_carries_the_board_espn_stored() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": 4,
                "draftStrategy": {
                    "draftList": [{"playerId": 16800}, {"playerId": 4429205}]
                },
            },
        )

    assert await submit(handler, "enabled") == BoardWrite(
        outcome="accepted", board=(16800, 4429205), reason=None
    )


@pytest.mark.anyio
async def test_a_refusal_names_the_condition_and_reports_no_board() -> None:
    assert await submit(refuse, "enabled") == BoardWrite(
        outcome="refused", board=None, reason=BoardWriteRefusal.DRAFT_IN_PROGRESS
    )


@pytest.mark.anyio
async def test_a_write_that_never_got_an_answer_is_not_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("gave up waiting")

    assert await submit(handler, "enabled") == BoardWrite(
        outcome="unacknowledged", board=None, reason=None
    )


@pytest.mark.anyio
async def test_a_write_the_adapter_held_back_is_the_one_a_resend_is_safe_for() -> None:
    http = build_client(
        lambda request: httpx.Response(503),
        TransportPolicy(max_attempts=1, cooldown_after_failures=1),
    )
    try:
        await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800],
            mode="enabled",
        )
        held_back = await submit_draft_board(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            player_ids=[16800],
            mode="enabled",
        )
    finally:
        await http.aclose()

    assert held_back == BoardWrite(
        outcome="not_submitted", board=None, reason="cooling_down"
    )


ROSTER_BODY = roster_body({16800: 20, 4429205: 2})
FILED = {"id": "bb95c842-0000-0000-0000-000000000000", "type": "ROSTER"}

BENCHED = LineupMove(player_id=4429205, from_slot_id=2, to_slot_id=20)
STARTED = LineupMove(player_id=16800, from_slot_id=20, to_slot_id=2)


def lineup_handler(write: httpx.Response) -> MockHandler:
    """The roster read every lineup change takes, and one answer to the write."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=ROSTER_BODY)
        return write

    return handler


async def set_lineup(
    handler: MockHandler, mode: WriteMode, placements: dict[int, int] | None = None
) -> LineupWrite:
    http = build_client(handler)
    try:
        return await submit_lineup(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            scoring_period=5,
            member_id="{SWID}",
            placements={16800: 2} if placements is None else placements,
            mode=mode,
        )
    finally:
        await http.aclose()


def read_only(request: httpx.Request) -> httpx.Response:
    if request.method != "GET":
        raise AssertionError("a write left the process")
    return httpx.Response(200, json=ROSTER_BODY)


@pytest.mark.anyio
async def test_a_disabled_installation_does_not_even_read() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    assert await set_lineup(handler, "disabled") == LineupWrite(
        outcome="not_submitted", reason="disabled"
    )


@pytest.mark.anyio
async def test_a_dry_run_reports_the_change_it_would_have_sent() -> None:
    assert await set_lineup(read_only, "dry_run") == LineupWrite(
        outcome="not_submitted", moves=(BENCHED, STARTED), reason="dry_run"
    )


@pytest.mark.anyio
async def test_a_lineup_already_set_is_not_reported_as_a_change_that_was_made() -> None:
    settled = await set_lineup(read_only, "enabled", placements={4429205: 2})

    assert settled == LineupWrite(outcome="not_submitted", reason="already_set")


@pytest.mark.anyio
async def test_an_accepted_change_carries_what_espn_filed_it_under() -> None:
    accepted = await set_lineup(
        lineup_handler(httpx.Response(200, json=FILED)), "enabled"
    )

    assert accepted == LineupWrite(
        outcome="accepted", moves=(BENCHED, STARTED), transaction_id=FILED["id"]
    )


@pytest.mark.anyio
async def test_a_refusal_carries_espn_s_own_words_where_it_cannot_name_the_type() -> (
    None
):
    refused = await set_lineup(
        lineup_handler(
            httpx.Response(
                409,
                json={
                    "messages": ["Player is locked."],
                    "details": [{"type": "TRAN_LINEUP_LOCKED"}],
                },
            )
        ),
        "enabled",
    )

    assert refused == LineupWrite(
        outcome="refused",
        moves=(BENCHED, STARTED),
        reason=LineupWriteRefusal.UNCLASSIFIED,
        detail="Player is locked.",
    )


@pytest.mark.anyio
async def test_a_change_that_never_got_an_answer_is_not_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=ROSTER_BODY)
        raise httpx.ReadTimeout("gave up waiting")

    assert await set_lineup(handler, "enabled") == LineupWrite(
        outcome="unacknowledged", moves=(BENCHED, STARTED)
    )


OTHER_TEAM_ID = 1
ROSTERS_BODY = rosters_body({4: {16800: 20}, OTHER_TEAM_ID: {4429205: 2}})
OFFER_ID = "7ae92f06-0000-4000-8000-000000000000"
LEAGUE_BODY = league_body(
    scoring_period=5, lineup_slot_counts={"0": 1, "2": 1, "20": 5}
)

OFFERED = TradeItem(
    player_id=16800, from_team_id=4, to_team_id=OTHER_TEAM_ID, from_lineup_slot_id=20
)
WANTED = TradeItem(
    player_id=4429205, from_team_id=OTHER_TEAM_ID, to_team_id=4, from_lineup_slot_id=2
)


def trade_handler(write: httpx.Response) -> MockHandler:
    """The reads a trade write takes, and one answer to the write itself."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            return write
        if request.url.params.get("view") == "mRoster":
            return httpx.Response(200, json=ROSTERS_BODY)
        return httpx.Response(200, json=LEAGUE_BODY)

    return handler


def reads_only(request: httpx.Request) -> httpx.Response:
    if request.method != "GET":
        raise AssertionError("a write left the process")
    return trade_handler(httpx.Response(500))(request)


async def propose(handler: MockHandler, mode: WriteMode) -> TradeWrite:
    http = build_client(handler)
    try:
        return await submit_trade_proposal(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            counterparty_team_id=OTHER_TEAM_ID,
            member_id="{SWID}",
            sends=[16800],
            receives=[4429205],
            mode=mode,
        )
    finally:
        await http.aclose()


async def respond(
    handler: MockHandler,
    mode: WriteMode,
    action: Literal["accept", "reject", "cancel"] = "accept",
) -> TradeWrite:
    http = build_client(handler)
    try:
        return await submit_trade_answer(
            http,
            action=action,
            season=2026,
            league_id=9998887,
            team_id=4,
            member_id="{SWID}",
            transaction_id=OFFER_ID,
            mode=mode,
        )
    finally:
        await http.aclose()


@pytest.mark.anyio
async def test_a_disabled_installation_proposes_nothing_and_does_not_even_read() -> (
    None
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    assert await propose(handler, "disabled") == TradeWrite(
        outcome="not_submitted", reason="disabled"
    )


@pytest.mark.anyio
async def test_a_dry_run_reports_the_offer_it_would_have_sent() -> None:
    assert await propose(reads_only, "dry_run") == TradeWrite(
        outcome="not_submitted", offer=(OFFERED, WANTED), reason="dry_run"
    )


@pytest.mark.anyio
async def test_an_accepted_offer_carries_what_espn_filed_it_under() -> None:
    offered = await propose(
        trade_handler(httpx.Response(200, json={"id": OFFER_ID, "status": "PENDING"})),
        "enabled",
    )

    assert offered == TradeWrite(
        outcome="accepted", offer=(OFFERED, WANTED), transaction_id=OFFER_ID
    )


@pytest.mark.anyio
async def test_a_refused_offer_reports_what_it_would_have_sent() -> None:
    # The offer is what says which package ESPN turned down, and a refusal
    # naming no package leaves that to be reconstructed from the request.
    refused = await propose(
        trade_handler(
            httpx.Response(
                409,
                json={
                    "messages": ["Player is trade locked."],
                    "details": [{"type": "TRAN_TRADE_LOCKED"}],
                },
            )
        ),
        "enabled",
    )

    assert refused == TradeWrite(
        outcome="refused",
        offer=(OFFERED, WANTED),
        reason=TradeWriteRefusal.UNCLASSIFIED,
        detail="Player is trade locked.",
    )


@pytest.mark.parametrize("mode", ["disabled", "dry_run"])
@pytest.mark.parametrize("action", ["accept", "reject", "cancel"])
@pytest.mark.anyio
async def test_answering_an_offer_short_of_enabled_sends_nothing(
    mode: WriteMode, action: Literal["accept", "reject", "cancel"]
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    assert await respond(handler, mode, action) == TradeWrite(
        outcome="not_submitted", reason=mode
    )


@pytest.mark.anyio
async def test_an_answer_espn_named_no_record_for_is_still_reported_accepted() -> None:
    answered = await respond(
        trade_handler(httpx.Response(200, json={"status": "PENDING"})), "enabled"
    )

    assert answered == TradeWrite(outcome="accepted", transaction_id=None)


@pytest.mark.anyio
async def test_a_failure_espn_reports_inside_a_success_is_refused_not_unknown() -> None:
    # `unacknowledged` tells the agent to go and reconcile, and the tools then
    # forbid the resend a refusal permits, so this outcome decides both.
    answered = await respond(
        trade_handler(
            httpx.Response(200, json={"id": "answer", "status": "FAILED_INVALIDPLAYER"})
        ),
        "enabled",
    )

    assert answered == TradeWrite(
        outcome="refused",
        reason=TradeWriteRefusal.UNCLASSIFIED,
        detail="ESPN filed the write FAILED_INVALIDPLAYER",
    )


ON_WAIVERS = 4372016
SWAP = RosterMove(add=ON_WAIVERS, drop=16800, drop_from_slot_id=20)


def acquisition_handler(
    write: httpx.Response, *, uses_budget: bool = False
) -> MockHandler:
    """The reads an add, a drop or a claim takes, and one answer to the write."""
    league = league_body(
        scoring_period=5,
        lineup_slot_counts={"0": 1, "2": 1, "20": 5},
        uses_budget=uses_budget,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            return write
        if request.url.params.get("view") == "mRoster":
            return httpx.Response(200, json=ROSTER_BODY)
        return httpx.Response(200, json=league)

    return handler


def acquisition_reads_only(request: httpx.Request) -> httpx.Response:
    if request.method != "GET":
        raise AssertionError("a write left the process")
    return acquisition_handler(httpx.Response(500))(request)


async def move_roster(handler: MockHandler, mode: WriteMode) -> AcquisitionWrite:
    http = build_client(handler)
    try:
        return await submit_roster_move(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            member_id="{SWID}",
            add=ON_WAIVERS,
            drop=16800,
            mode=mode,
        )
    finally:
        await http.aclose()


async def claim(
    handler: MockHandler, mode: WriteMode, bid: int | None = None
) -> AcquisitionWrite:
    http = build_client(handler)
    try:
        return await submit_waiver_claim(
            http,
            season=2026,
            league_id=9998887,
            team_id=4,
            member_id="{SWID}",
            add=ON_WAIVERS,
            drop=16800,
            bid=bid,
            mode=mode,
        )
    finally:
        await http.aclose()


@pytest.mark.anyio
async def test_a_disabled_installation_moves_and_claims_nobody_and_reads_nothing() -> (
    None
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a request left the process")

    nothing = AcquisitionWrite(outcome="not_submitted", reason="disabled")
    assert await move_roster(handler, "disabled") == nothing
    assert await claim(handler, "disabled") == nothing


@pytest.mark.anyio
async def test_a_dry_run_reports_the_move_and_the_claim_it_would_have_sent() -> None:
    planned = AcquisitionWrite(outcome="not_submitted", move=SWAP, reason="dry_run")
    assert await move_roster(acquisition_reads_only, "dry_run") == planned
    assert await claim(acquisition_reads_only, "dry_run") == planned


@pytest.mark.anyio
async def test_an_accepted_move_carries_what_espn_filed_it_under() -> None:
    moved = await move_roster(
        acquisition_handler(httpx.Response(200, json=FILED | {"status": "EXECUTED"})),
        "enabled",
    )

    assert moved == AcquisitionWrite(
        outcome="accepted", move=SWAP, transaction_id=FILED["id"]
    )


@pytest.mark.anyio
async def test_a_refused_claim_names_the_condition_and_carries_espn_s_words() -> None:
    refused = await claim(
        acquisition_handler(
            httpx.Response(
                409,
                json={
                    "messages": ["Jaylen Waddle is not on waivers"],
                    "details": [{"type": "TRAN_PLAYER_NOT_WAIVERS"}],
                },
            )
        ),
        "enabled",
    )

    assert refused == AcquisitionWrite(
        outcome="refused",
        move=SWAP,
        reason=AcquisitionWriteRefusal.NOT_ON_WAIVERS,
        detail="Jaylen Waddle is not on waivers",
    )


@pytest.mark.anyio
async def test_a_move_that_never_got_an_answer_is_not_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            raise httpx.ReadTimeout("gave up waiting")
        return acquisition_reads_only(request)

    assert await move_roster(handler, "enabled") == AcquisitionWrite(
        outcome="unacknowledged", move=SWAP
    )


@pytest.mark.anyio
async def test_a_claim_without_a_bid_where_the_league_bids_is_refused_unsent() -> None:
    # Sent as it stands it would be a bid of nothing nobody chose.
    with pytest.raises(ValueError, match="names a bid"):
        await claim(
            acquisition_handler(httpx.Response(500), uses_budget=True), "enabled"
        )


@pytest.mark.anyio
async def test_a_bid_where_the_league_has_no_budget_is_refused_unsent() -> None:
    with pytest.raises(ValueError, match="carries no bid"):
        await claim(acquisition_handler(httpx.Response(500)), "enabled", bid=7)


@pytest.mark.anyio
async def test_a_claim_in_a_league_without_waivers_is_refused_unsent() -> None:
    # ESPN keeps the budget populated in a league that never claims, so it is
    # not what says whether a claim exists here.
    league = league_body(
        scoring_period=5, lineup_slot_counts={"0": 1, "20": 5}, uses_budget=True
    )
    league["settings"]["acquisitionSettings"]["acquisitionType"] = "FREEAGENCY"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            raise AssertionError("a write left the process")
        return httpx.Response(200, json=league)

    with pytest.raises(ValueError, match="runs no waivers"):
        await claim(handler, "enabled", bid=7)
