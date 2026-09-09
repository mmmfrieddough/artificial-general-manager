"""How far a write may get, and what became of the one that went all the way.

An MCP child's environment is nearly bare, so an unset variable is the ordinary
state rather than a misconfiguration, and silence has to mean no writes.
"""

import os
from collections.abc import Coroutine, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from espn_fantasy import (
    BoardWriteRefusal,
    LineupMove,
    LineupWriteRefusal,
    TradeItem,
    TradeWriteRefusal,
    accept_trade,
    cancel_trade,
    classify_board_write_refusal,
    classify_lineup_write_refusal,
    classify_trade_write_refusal,
    plan_lineup_change,
    plan_trade,
    propose_trade,
    reject_trade,
    write_draft_board,
    write_lineup,
)
from espn_fantasy.transport import (
    EspnCooldownError,
    EspnHttpClient,
    EspnStatusError,
    EspnUnavailableError,
)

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
    """Set the lineup once, and name what happened to it.

    A dry run plans against the same fresh read and stops there, so what comes
    back is the change that would have been submitted. Having nothing to do
    outranks the mode: a dry run against a lineup that already stands as asked
    comes back `already_set`.
    """
    if mode == "disabled":
        return LineupWrite(outcome="not_submitted", reason=mode)
    try:
        moves = await plan_lineup_change(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            placements=placements,
        )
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
    """What became of one trade action.

    Each action is submitted and classified on its own. Reaching one says
    nothing about whether the next is permitted, which is the whole of what
    separate gates means here.
    """

    outcome: WriteOutcome
    offer: tuple[TradeItem, ...] = ()
    """What the offer moves, planned against the rosters this submission read.
    Empty on every action but a proposal, which has nothing to plan."""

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
    scoring_period: int,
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
    except EspnCooldownError:
        return TradeWrite(outcome="not_submitted", reason="cooling_down")
    if mode == "dry_run":
        return TradeWrite(outcome="not_submitted", offer=items, reason=mode)
    return await _submitted(
        propose_trade(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            counterparty_team_id=counterparty_team_id,
            scoring_period=scoring_period,
            member_id=member_id,
            items=items,
        ),
        offer=items,
    )


async def submit_trade_response(
    http: EspnHttpClient,
    *,
    action: Literal["accept", "reject", "cancel"],
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
    comment: str | None = None,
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
    write: Coroutine[None, None, str | None]
    match action:
        case "accept":
            write = accept_trade(
                http,
                season=season,
                league_id=league_id,
                team_id=team_id,
                scoring_period=scoring_period,
                member_id=member_id,
                transaction_id=transaction_id,
            )
        case "reject":
            write = reject_trade(
                http,
                season=season,
                league_id=league_id,
                team_id=team_id,
                scoring_period=scoring_period,
                member_id=member_id,
                transaction_id=transaction_id,
                comment=comment,
            )
        case "cancel":
            write = cancel_trade(
                http,
                season=season,
                league_id=league_id,
                team_id=team_id,
                scoring_period=scoring_period,
                member_id=member_id,
                transaction_id=transaction_id,
            )
    return await _submitted(write)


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
