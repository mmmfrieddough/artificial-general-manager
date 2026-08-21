"""How far a write may get, and what became of the one that went all the way.

An MCP child's environment is nearly bare, so an unset variable is the ordinary
state rather than a misconfiguration, and silence has to mean no writes.
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from espn_fantasy import (
    BoardWriteRefusal,
    classify_board_write_refusal,
    write_draft_board,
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


@dataclass(frozen=True, slots=True)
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
