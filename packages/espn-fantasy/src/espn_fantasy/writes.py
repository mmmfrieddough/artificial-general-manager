"""Semantic writes: whether ESPN will take one, and what its refusal meant."""

from enum import Enum, auto

from .draft import DraftSchedule
from .transport import EspnStatusError


class BoardWriteWindow(Enum):
    OPEN = auto()

    DRAFT_IN_PROGRESS = auto()

    DRAFT_COMPLETE = auto()
    """Terminal: the board does not reopen on its own, so there is nothing to
    wait for."""


def board_write_window(schedule: DraftSchedule) -> BoardWriteWindow:
    """Whether the board may still be written, from flags read immediately before.

    Completion is answered first because it is the terminal condition.
    """
    if schedule.drafted:
        return BoardWriteWindow.DRAFT_COMPLETE
    if schedule.in_progress:
        return BoardWriteWindow.DRAFT_IN_PROGRESS
    return BoardWriteWindow.OPEN


class BoardWriteRefusal(Enum):
    DRAFT_IN_PROGRESS = auto()
    DRAFT_COMPLETE = auto()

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
