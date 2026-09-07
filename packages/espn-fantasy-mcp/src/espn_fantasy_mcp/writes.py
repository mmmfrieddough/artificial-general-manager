"""How far a write may get, and what became of the one that went all the way.

An MCP child's environment is nearly bare, so an unset variable is the ordinary
state rather than a misconfiguration, and silence has to mean no writes.
"""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from espn_fantasy import (
    BoardWriteRefusal,
    LineupMove,
    LineupWriteRefusal,
    classify_board_write_refusal,
    classify_lineup_write_refusal,
    plan_lineup_change,
    refusal_detail,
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


type BoardWriteOutcome = Literal[
    "accepted", "refused", "unacknowledged", "not_submitted"
]
"""What became of one board write.

`refused` did not land and leaves the board as it was. `unacknowledged` may
have landed and is settled by reading the board, never by sending it again.
`not_submitted` never reached ESPN and is the only one a resend is safe for.
"""


@dataclass(frozen=True)
class BoardWrite:
    outcome: BoardWriteOutcome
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


type LineupWriteOutcome = Literal[
    "accepted", "refused", "unacknowledged", "not_submitted"
]
"""What became of one lineup write, read the same way a board write's is."""

type LineupWriteReason = (
    WriteMode | LineupWriteRefusal | Literal["cooling_down", "already_set"]
)


@dataclass(frozen=True)
class LineupWrite:
    outcome: LineupWriteOutcome
    moves: tuple[LineupMove, ...]
    """What the change moves, read from the roster this submission built its
    payload from. A dry run carries it too, so a plan that was never sent still
    says what it would have done. Empty where nothing was planned: an
    installation permitting no writes reads no roster."""

    transaction_id: str | None
    """What ESPN filed the change under, where it accepted it and said so."""

    reason: LineupWriteReason | None

    detail: str | None
    """ESPN's own words for a refusal. The type space for this write is
    uncharacterized, so most refusals classify as unclassified and this is what
    says why."""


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
    back is the change that would have been submitted.
    """
    if mode == "disabled":
        return LineupWrite(
            outcome="not_submitted",
            moves=(),
            transaction_id=None,
            reason=mode,
            detail=None,
        )
    try:
        moves = await plan_lineup_change(
            http,
            season=season,
            league_id=league_id,
            team_id=team_id,
            placements=placements,
        )
    except EspnCooldownError:
        return LineupWrite(
            outcome="not_submitted",
            moves=(),
            transaction_id=None,
            reason="cooling_down",
            detail=None,
        )
    if mode != "enabled" or not moves:
        return LineupWrite(
            outcome="not_submitted",
            moves=moves,
            transaction_id=None,
            reason=mode if moves else "already_set",
            detail=None,
        )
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
        return LineupWrite(
            outcome="not_submitted",
            moves=moves,
            transaction_id=None,
            reason="cooling_down",
            detail=None,
        )
    except EspnStatusError as refusal:
        return LineupWrite(
            outcome="refused",
            moves=moves,
            transaction_id=None,
            reason=classify_lineup_write_refusal(refusal),
            detail=refusal_detail(refusal),
        )
    except EspnUnavailableError:
        # ESPN committing a write the client stopped waiting for has been
        # observed.
        return LineupWrite(
            outcome="unacknowledged",
            moves=moves,
            transaction_id=None,
            reason=None,
            detail=None,
        )
    return LineupWrite(
        outcome="accepted",
        moves=moves,
        transaction_id=filed,
        reason=None,
        detail=None,
    )
