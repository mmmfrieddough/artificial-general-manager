"""How far a write may get, and what became of the one that went all the way.

An MCP child's environment is nearly bare, so an unset variable is the ordinary
state rather than a misconfiguration, and silence has to mean no writes.
"""

import os
from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from espn_fantasy import (
    AcquisitionWriteRefusal,
    BoardWriteRefusal,
    LineupMove,
    LineupWriteRefusal,
    RosterMove,
    TradeAnswer,
    TradeItem,
    TradeWriteRefusal,
    answer_trade,
    cancel_waiver_claim,
    check_claim_order,
    classify_acquisition_write_refusal,
    classify_board_write_refusal,
    classify_lineup_write_refusal,
    classify_trade_write_refusal,
    file_waiver_claim,
    plan_lineup_change,
    plan_roster_move,
    plan_slot_moves,
    plan_trade,
    propose_trade,
    read_league,
    write_claim_order,
    write_draft_board,
    write_lineup,
    write_roster_move,
)
from espn_fantasy.transport import (
    EspnCooldownError,
    EspnHttpClient,
    EspnStatusError,
    EspnUnavailableError,
)
from fantasy_engine import ClaimAllocation, resolve_claim_allocation

WRITE_MODE_VARIABLE = "AGM_ESPN_WRITE_MODE"

type WriteMode = Literal["disabled", "dry_run", "enabled"]


def configured_write_mode() -> WriteMode:
    match os.environ.get(WRITE_MODE_VARIABLE):
        case "enabled":
            return "enabled"
        # Hyphenated in the configuration, underscored in Python: setting
        # `dry_run` in an `env` block is unrecognized and disables writes.
        case "dry-run":
            return "dry_run"
        case _:
            return "disabled"


type WriteOutcome = Literal["accepted", "refused", "unacknowledged", "not_submitted"]
"""What became of one write.

`refused` did not land and leaves the state as it was. `unacknowledged` may
have landed and is settled by reading that state back, never by sending it
again. `not_submitted` never reached ESPN and is the only one a resend is safe
for.
"""


@dataclass(frozen=True)
class BoardWrite:
    outcome: WriteOutcome
    board: tuple[int, ...] | None
    """What ESPN stored, where it accepted the write and said so."""

    reason: WriteMode | BoardWriteRefusal | Literal["cooling_down"] | None


async def submit_draft_board(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    player_ids: Sequence[int],
    mode: WriteMode,
) -> BoardWrite:
    """Write the board once, and name what happened to it.

    One submission and no more. What to do about the outcome is the caller's.
    """
    if mode != "enabled":
        return BoardWrite(outcome="not_submitted", board=None, reason=mode)
    try:
        stored = await write_draft_board(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            player_ids=player_ids,
        )
    except EspnCooldownError:
        return BoardWrite(outcome="not_submitted", board=None, reason="cooling_down")
    except EspnStatusError as refusal:
        return BoardWrite(
            outcome="refused", board=None, reason=classify_board_write_refusal(refusal)
        )
    except EspnUnavailableError:
        # ESPN committing a write the client stopped waiting for has been
        # observed.
        return BoardWrite(outcome="unacknowledged", board=None, reason=None)
    return BoardWrite(outcome="accepted", board=stored, reason=None)


type LineupWriteReason = (
    WriteMode | LineupWriteRefusal | Literal["cooling_down", "already_set"]
)


@dataclass(frozen=True)
class LineupWrite:
    outcome: WriteOutcome
    moves: tuple[LineupMove, ...] = ()
    """What the change moves, planned against the roster this submission read.
    Empty where nothing was planned."""

    transaction_id: str | None = None
    """What ESPN filed the change under, where it accepted it and said so."""

    reason: LineupWriteReason | None = None

    detail: str | None = None
    """ESPN's own words for a refusal."""


async def submit_lineup(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    placements: Mapping[int, int],
    mode: WriteMode,
) -> LineupWrite:
    """Set the lineup once, and name what happened to it."""
    return await _submit_moves(
        http,
        lambda: plan_lineup_change(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            placements=placements,
        ),
        season=season,
        league_id=league_id,
        team_id=team_id,
        scoring_period=scoring_period,
        member_id=member_id,
        mode=mode,
    )


async def submit_slot_moves(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    destinations: Mapping[int, int],
    mode: WriteMode,
) -> LineupWrite:
    """Move these players once, and name what happened to them."""
    return await _submit_moves(
        http,
        lambda: plan_slot_moves(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            destinations=destinations,
        ),
        season=season,
        league_id=league_id,
        team_id=team_id,
        scoring_period=scoring_period,
        member_id=member_id,
        mode=mode,
    )


async def _submit_moves(
    http: EspnHttpClient,
    plan: Callable[[], Awaitable[tuple[LineupMove, ...]]],
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    mode: WriteMode,
) -> LineupWrite:
    """Send what `plan` makes of the roster as one transaction, once.

    A dry run plans against the same fresh read and stops there, so what comes
    back is the change that would have been submitted. Having nothing to do
    outranks the mode: a dry run against a lineup that already stands as asked
    comes back `already_set`.
    """
    if mode == "disabled":
        return LineupWrite(outcome="not_submitted", reason=mode)
    try:
        moves = await plan()
    except EspnCooldownError:
        return LineupWrite(outcome="not_submitted", reason="cooling_down")
    if not moves:
        return LineupWrite(outcome="not_submitted", reason="already_set")
    if mode == "dry_run":
        return LineupWrite(outcome="not_submitted", moves=moves, reason=mode)
    try:
        filed = await write_lineup(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            scoring_period=scoring_period,
            member_id=member_id,
            moves=moves,
        )
    except EspnCooldownError:
        return LineupWrite(outcome="not_submitted", moves=moves, reason="cooling_down")
    except EspnStatusError as refusal:
        return LineupWrite(
            outcome="refused",
            moves=moves,
            reason=classify_lineup_write_refusal(refusal),
            detail=refusal.detail,
        )
    except EspnUnavailableError:
        # ESPN committing a write the client stopped waiting for has been
        # observed.
        return LineupWrite(outcome="unacknowledged", moves=moves)
    return LineupWrite(outcome="accepted", moves=moves, transaction_id=filed)


type TradeWriteReason = WriteMode | TradeWriteRefusal | Literal["cooling_down"]


@dataclass(frozen=True)
class TradeWrite:
    outcome: WriteOutcome
    offer: tuple[TradeItem, ...] = ()
    """What the offer moves, planned against the rosters this submission read.
    Empty where nothing was planned, which is every action but a proposal."""

    transaction_id: str | None = None
    """What ESPN filed the action under, where it accepted it and named one.
    ESPN is not obliged to name one, so this being absent on an accepted write
    means the record is read back rather than that anything went wrong."""

    reason: TradeWriteReason | None = None

    detail: str | None = None
    """ESPN's own words for a refusal."""


async def submit_trade_proposal(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    counterparty_team_id: int,
    member_id: str,
    sends: Sequence[int],
    receives: Sequence[int],
    mode: WriteMode,
) -> TradeWrite:
    """Offer the trade once, and name what happened to it.

    A dry run plans against the same fresh rosters and stops there, so what
    comes back is the offer that would have been sent.
    """
    if mode == "disabled":
        return TradeWrite(outcome="not_submitted", reason=mode)
    try:
        items = await plan_trade(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            counterparty_team_id=counterparty_team_id,
            sends=sends,
            receives=receives,
        )
        if mode == "dry_run":
            return TradeWrite(outcome="not_submitted", offer=items, reason=mode)
        period = await _current_period(http, season=season, league_id=league_id)
    except EspnCooldownError:
        return TradeWrite(outcome="not_submitted", reason="cooling_down")
    return await _submitted(
        propose_trade(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            counterparty_team_id=counterparty_team_id,
            scoring_period=period,
            member_id=member_id,
            items=items,
        ),
        offer=items,
    )


async def submit_trade_answer(
    http: EspnHttpClient,
    *,
    action: TradeAnswer,
    season: int,
    league_id: int,
    team_id: int,
    member_id: str,
    transaction_id: str,
    mode: WriteMode,
) -> TradeWrite:
    """Answer an outstanding offer once, and name what happened to it.

    There is nothing to plan against a read here: the payload names the offer
    and carries no state it does not intend to change. So a dry run has
    nothing to report beyond not having sent, and whether the offer is still
    outstanding is settled by ESPN's refusal rather than by a read taken here.
    """
    if mode != "enabled":
        return TradeWrite(outcome="not_submitted", reason=mode)
    try:
        period = await _current_period(http, season=season, league_id=league_id)
    except EspnCooldownError:
        return TradeWrite(outcome="not_submitted", reason="cooling_down")
    return await _submitted(
        answer_trade(
            http,
            action=action,
            season=season,
            league_id=league_id,
            team_id=team_id,
            scoring_period=period,
            member_id=member_id,
            transaction_id=transaction_id,
        )
    )


async def _current_period(http: EspnHttpClient, *, season: int, league_id: int) -> int:
    """The week a write is filed under.

    Read here rather than passed in, so a mode that sends nothing answers
    without spending the request.
    """
    league = await read_league(http, season=season, league_id=league_id)
    return int(league.current_scoring_period)


async def _submitted(
    write: Coroutine[None, None, str | None], *, offer: tuple[TradeItem, ...] = ()
) -> TradeWrite:
    try:
        filed = await write
    except EspnCooldownError:
        return TradeWrite(outcome="not_submitted", offer=offer, reason="cooling_down")
    except EspnStatusError as refusal:
        return TradeWrite(
            outcome="refused",
            offer=offer,
            reason=classify_trade_write_refusal(refusal),
            detail=refusal.detail,
        )
    except EspnUnavailableError:
        # ESPN committing a write the client stopped waiting for has been
        # observed.
        return TradeWrite(outcome="unacknowledged", offer=offer)
    return TradeWrite(outcome="accepted", offer=offer, transaction_id=filed)


type AcquisitionWriteReason = (
    WriteMode | AcquisitionWriteRefusal | Literal["cooling_down"]
)


@dataclass(frozen=True)
class AcquisitionWrite:
    outcome: WriteOutcome
    move: RosterMove | None = None
    """What the write sends, planned against the roster this submission read.
    Nothing where nothing was planned."""

    transaction_id: str | None = None
    """What ESPN filed the write under, where it accepted it and named one."""

    reason: AcquisitionWriteReason | None = None

    detail: str | None = None
    """ESPN's own words for a refusal."""


async def submit_roster_move(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    member_id: str,
    add: int | None,
    drop: int | None,
    mode: WriteMode,
) -> AcquisitionWrite:
    """Take a free agent, drop a player, or both, once, and name what happened.

    A dry run plans against the same fresh roster and stops there.
    """
    if mode == "disabled":
        return AcquisitionWrite(outcome="not_submitted", reason=mode)
    try:
        move = await plan_roster_move(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            add=add,
            drop=drop,
        )
        if mode == "dry_run":
            return AcquisitionWrite(outcome="not_submitted", move=move, reason=mode)
        period = await _current_period(http, season=season, league_id=league_id)
    except EspnCooldownError:
        return AcquisitionWrite(outcome="not_submitted", reason="cooling_down")
    return await _acquired(
        write_roster_move(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            scoring_period=period,
            member_id=member_id,
            move=move,
        ),
        move=move,
    )


async def submit_waiver_claim(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    member_id: str,
    add: int,
    drop: int | None,
    bid: int | None,
    mode: WriteMode,
) -> AcquisitionWrite:
    """File the claim once, and name what happened to it.

    `bid` is present exactly where the league bids for players: a claim
    without one in a league that bids would go in as a bid of nothing, and a
    bid in a league that does not is a number ESPN has no budget to hold it
    against. Either is refused here rather than sent.
    """
    if mode == "disabled":
        return AcquisitionWrite(outcome="not_submitted", reason=mode)
    try:
        league = await read_league(http, season=season, league_id=league_id)
        allocation = resolve_claim_allocation(
            has_waivers=league.acquisition.has_waivers(),
            uses_budget=league.acquisition.uses_acquisition_budget,
        )
        if allocation is ClaimAllocation.IMMEDIATE:
            raise ValueError(
                "this league runs no waivers, so a player is added outright "
                "rather than claimed"
            )
        if (allocation is ClaimAllocation.BUDGET) != (bid is not None):
            raise ValueError(
                "this league bids for players, so a claim names a bid"
                if bid is None
                else "this league has no budget, so a claim carries no bid"
            )
        move = await plan_roster_move(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            add=add,
            drop=drop,
        )
    except EspnCooldownError:
        return AcquisitionWrite(outcome="not_submitted", reason="cooling_down")
    if mode == "dry_run":
        return AcquisitionWrite(outcome="not_submitted", move=move, reason=mode)
    return await _acquired(
        file_waiver_claim(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            scoring_period=int(league.current_scoring_period),
            member_id=member_id,
            move=move,
            bid=bid or 0,
        ),
        move=move,
    )


async def submit_claim_cancel(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    member_id: str,
    transaction_id: str,
    mode: WriteMode,
) -> AcquisitionWrite:
    """Withdraw a pending claim once, and name what happened.

    The payload names the claim and carries nothing else, so a dry run has
    nothing to report beyond not having sent.
    """
    if mode != "enabled":
        return AcquisitionWrite(outcome="not_submitted", reason=mode)
    try:
        period = await _current_period(http, season=season, league_id=league_id)
    except EspnCooldownError:
        return AcquisitionWrite(outcome="not_submitted", reason="cooling_down")
    return await _acquired(
        cancel_waiver_claim(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            scoring_period=period,
            member_id=member_id,
            transaction_id=transaction_id,
        )
    )


async def submit_claim_order(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    transaction_ids: Sequence[str],
    mode: WriteMode,
) -> AcquisitionWrite:
    """Set the order of this team's pending claims once, and name what happened.

    A dry run checks the order against the same fresh read and stops there.
    """
    if mode == "disabled":
        return AcquisitionWrite(outcome="not_submitted", reason=mode)
    try:
        league = await read_league(http, season=season, league_id=league_id)
        if league.acquisition.uses_acquisition_budget:
            raise ValueError(
                "this league bids for players, and how ESPN orders claims "
                "beside their bids is not established, so this sets no order"
            )
        await check_claim_order(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            transaction_ids=transaction_ids,
        )
    except EspnCooldownError:
        return AcquisitionWrite(outcome="not_submitted", reason="cooling_down")
    if mode == "dry_run":
        return AcquisitionWrite(outcome="not_submitted", reason=mode)
    return await _acquired(
        write_claim_order(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            transaction_ids=transaction_ids,
        )
    )


async def _acquired(
    write: Coroutine[None, None, str | None],
    *,
    move: RosterMove | None = None,
) -> AcquisitionWrite:
    try:
        filed = await write
    except EspnCooldownError:
        return AcquisitionWrite(
            outcome="not_submitted", move=move, reason="cooling_down"
        )
    except EspnStatusError as refusal:
        return AcquisitionWrite(
            outcome="refused",
            move=move,
            reason=classify_acquisition_write_refusal(refusal),
            detail=refusal.detail,
        )
    except EspnUnavailableError:
        # ESPN committing a write the client stopped waiting for has been
        # observed.
        return AcquisitionWrite(outcome="unacknowledged", move=move)
    return AcquisitionWrite(outcome="accepted", move=move, transaction_id=filed)
