"""Semantic writes: what one puts on the wire, and what a refusal of it meant."""

from collections.abc import Sequence
from enum import StrEnum, auto

from .draft import parse_draft_board
from .reads import DRAFT_BOARD as BOARD_READ
from .reads import _parsed
from .transport import EspnHttpClient, EspnStatusError, EspnUnavailableError

WRITES_BASE = "https://lm-api-writes.fantasy.espn.com/apis/v3/games/ffl"
"""ESPN answers writes on a host of its own, which refuses a `GET` outright, so
a read of what a write stored is a separate request to the reads host."""

DRAFT_BOARD = "draft_board_write"


class BoardWriteRefusal(StrEnum):
    """Why a board write did not land."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    DRAFT_IN_PROGRESS = auto()
    DRAFT_COMPLETE = auto()
    """Terminal: the board does not reopen on its own, so there is nothing to
    wait for."""

    NOT_TEAM_OWNER = auto()
    """ESPN decides ownership ahead of draft state, so this reports nothing
    about whether the board was open."""

    NOT_FOUND = auto()
    """ESPN's type for this names no part of the address, so the team, the
    league, and the season path are all still candidates."""

    REJECTED_BOARD = auto()
    """ESPN validates the list before it stores it, so a refusal here leaves
    the board exactly as it was."""

    UNCLASSIFIED = auto()


_REFUSAL_BY_TYPE = {
    "DRAFT_ALREADY_INPROGRESS": BoardWriteRefusal.DRAFT_IN_PROGRESS,
    "DRAFT_ALREADY_COMPLETE": BoardWriteRefusal.DRAFT_COMPLETE,
    "AUTH_UNAUTHORIZED_FOR_TEAM": BoardWriteRefusal.NOT_TEAM_OWNER,
    "GENERAL_NOT_FOUND": BoardWriteRefusal.NOT_FOUND,
    "PLAYER_NOT_FOUND_PLAYERPOOL": BoardWriteRefusal.REJECTED_BOARD,
    "DRAFTSTRATEGY_PLAYERLIST_DUPLICATE": BoardWriteRefusal.REJECTED_BOARD,
}

UNTYPED_REFUSAL_STATUS = 400
"""`Invalid Input.`, the one refusal ESPN sends with no type. A `400` with no
envelope at all came from something else and means nothing here."""


def classify_board_write_refusal(error: EspnStatusError) -> BoardWriteRefusal:
    """Why ESPN refused a board write.

    The type is the only channel that names a condition, since one status
    covers several: both conditions closing the board share `409`, so reading
    that status alone reports a draft still to come as one already over.
    """
    if error.error is None:
        return BoardWriteRefusal.UNCLASSIFIED
    if error.error.error_type is not None:
        return _REFUSAL_BY_TYPE.get(
            error.error.error_type, BoardWriteRefusal.UNCLASSIFIED
        )
    if error.status_code == UNTYPED_REFUSAL_STATUS:
        return BoardWriteRefusal.REJECTED_BOARD
    return BoardWriteRefusal.UNCLASSIFIED


async def write_draft_board(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    player_ids: Sequence[int],
) -> tuple[int, ...]:
    """Store this exact list, in this order, as the team's draft board.

    The board is replaced whole rather than amended: a shorter list truncates
    what was there and an empty one clears it. `positionStrategy` and
    `roundStrategy` are named as empty lists because a stale one survives a
    draft reset.

    Returns the board as ESPN reports it back rather than as it was sent.
    """
    try:
        payload = await http.post_json(
            operation=DRAFT_BOARD,
            url=(
                f"{WRITES_BASE}/seasons/{season}/segments/0"
                f"/leagues/{league_id}/teams/{team_id}"
            ),
            json_body={
                "draftStrategy": {
                    "draftList": [{"playerId": player_id} for player_id in player_ids],
                    "positionStrategy": [],
                    "roundStrategy": [],
                }
            },
        )
    finally:
        # A write ESPN never acknowledged may still have landed, so a board
        # cached before it is no longer evidence of what is stored.
        http.invalidate(BOARD_READ)
    stored = _parsed(DRAFT_BOARD, payload, parse_draft_board)
    if stored is None:
        # An answer naming no board leaves what was stored unknown rather than
        # empty, and reading is what settles either one.
        raise EspnUnavailableError(DRAFT_BOARD, "the answer carried no board")
    return stored
