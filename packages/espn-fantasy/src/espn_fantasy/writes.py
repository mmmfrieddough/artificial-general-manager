"""Semantic writes: what one puts on the wire, and what a refusal of it meant."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto

from .draft import parse_draft_board
from .league import BENCH_SLOT, INJURED_RESERVE_SLOT
from .reads import BEFORE_WRITE_MAX_AGE, _parsed, read_roster
from .reads import DRAFT_BOARD as BOARD_READ
from .reads import ROSTER as ROSTER_READ
from .reads import ROSTERS as ROSTERS_READ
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


LINEUP = "lineup_write"

ROSTER_TRANSACTION = "ROSTER"
"""ESPN's transaction type for a lineup change inside the period being played.
A period past the one the league is on is a `FUTURE_ROSTER` instead, which
nothing here sends."""

LINEUP_ITEM = "LINEUP"
"""The item type that moves a player between slots. `fromSlotId` and `toSlotId`
are what ESPN's own client names them before it serializes; on the wire they
are `fromLineupSlotId` and `toLineupSlotId`, matching what a read returns."""

STANDING_STATUSES = frozenset({"PENDING", "EXECUTED", "CANCELED"})
"""The transaction statuses ESPN's own table does not mark as failures. It
marks thirty-odd others as failures, one per condition a transaction can be
refused on, so a status outside this set did not succeed however the request
was answered. Absence is not one of them: a record carrying no status key at
all has been read back from ESPN."""


class LineupWriteRefusal(StrEnum):
    """Why a lineup write did not land."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    SLOT_FULL = auto()
    """More players in a slot than the league seats there."""

    NOT_TEAM_OWNER = auto()
    NOT_FOUND = auto()
    UNCLASSIFIED = auto()
    """The type space for this write is uncharacterized, so most refusals land
    here and ESPN's own message is what says why."""


_LINEUP_REFUSAL_BY_TYPE = {
    "TRAN_ROSTER_SLOT_LIMIT_EXCEEDED": LineupWriteRefusal.SLOT_FULL,
    "TRAN_ROSTER_SLOT_LIMIT_EXCEEDED_LM": LineupWriteRefusal.SLOT_FULL,
    "AUTH_UNAUTHORIZED_FOR_TEAM": LineupWriteRefusal.NOT_TEAM_OWNER,
    "GENERAL_NOT_FOUND": LineupWriteRefusal.NOT_FOUND,
}


def classify_lineup_write_refusal(error: EspnStatusError) -> LineupWriteRefusal:
    """Why ESPN refused a lineup write.

    Only the types this has grounds for are named. Nothing is inferred from the
    status, which covers several conditions at once here, and an unrecognized
    type is reported as unclassified rather than mapped to the nearest member.
    """
    if error.error is None or error.error.error_type is None:
        return LineupWriteRefusal.UNCLASSIFIED
    return _LINEUP_REFUSAL_BY_TYPE.get(
        error.error.error_type, LineupWriteRefusal.UNCLASSIFIED
    )


def refusal_detail(error: EspnStatusError) -> str | None:
    """What ESPN said about a refusal, in its own words.

    The classification above names few conditions, so without this a caller
    holding `unclassified` has nothing to act on.
    """
    if error.error is None or not error.error.messages:
        return None
    return " ".join(error.error.messages)


@dataclass(frozen=True, slots=True)
class LineupMove:
    """One player changing slots."""

    player_id: int
    from_slot_id: int
    to_slot_id: int


async def plan_lineup_change(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    placements: Mapping[int, int],
) -> tuple[LineupMove, ...]:
    """What setting this team to `placements` would move, against the roster now.

    `placements` is the whole started lineup, each player against the slot he
    is to start in; every other rostered player is benched. A player on injured
    reserve stays there, since activating one is a roster move rather than a
    lineup change, and naming him is refused rather than silently dropped.

    The read is taken here rather than passed in, because each item carries the
    slot the player is leaving and a stale one describes a lineup that has
    since moved. Nothing is checked for legality: the placements come from
    somewhere that establishes it, and ESPN refuses what is left.
    """
    roster = await read_roster(
        http,
        season=season,
        league_id=league_id,
        team_id=team_id,
        max_age=BEFORE_WRITE_MAX_AGE,
    )
    held = {entry.player.player_id: entry.lineup_slot_id for entry in roster.entries}
    unrostered = sorted(set(placements) - set(held))
    if unrostered:
        raise ValueError(f"not on this roster: {unrostered}")
    reserved = sorted(
        player_id for player_id in placements if held[player_id] == INJURED_RESERVE_SLOT
    )
    if reserved:
        raise ValueError(f"on injured reserve: {reserved}")
    moves = [
        LineupMove(player_id=player_id, from_slot_id=from_slot, to_slot_id=to_slot)
        for player_id, from_slot in held.items()
        if from_slot != INJURED_RESERVE_SLOT
        and (to_slot := placements.get(player_id, BENCH_SLOT)) != from_slot
    ]
    # Whoever leaves a seat goes ahead of whoever takes one, so a swap never
    # reads as two players in a slot that holds one. Whether ESPN weighs the
    # items together or in turn is uncharacterized, and this order is correct
    # under either.
    moves.sort(key=lambda move: (move.to_slot_id != BENCH_SLOT, move.player_id))
    return tuple(moves)


async def write_lineup(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    moves: Sequence[LineupMove],
) -> str:
    """Submit exactly these moves as one transaction, and return its id.

    Unlike the draft board this amends rather than replaces: a player no item
    names keeps the slot he holds, so the payload carries only what changes.

    The id is what the transaction history reports the change under. An answer
    naming none, or naming a status ESPN counts as a failure, leaves the
    outcome unknown rather than successful.
    """
    try:
        payload = await http.post_json(
            operation=LINEUP,
            url=(
                f"{WRITES_BASE}/seasons/{season}/segments/0"
                f"/leagues/{league_id}/transactions/"
            ),
            json_body={
                "isLeagueManager": False,
                "teamId": team_id,
                "memberId": member_id,
                "type": ROSTER_TRANSACTION,
                "executionType": "EXECUTE",
                "scoringPeriodId": scoring_period,
                "items": [
                    {
                        "playerId": move.player_id,
                        "type": LINEUP_ITEM,
                        "fromLineupSlotId": move.from_slot_id,
                        "toLineupSlotId": move.to_slot_id,
                    }
                    for move in moves
                ],
            },
        )
    finally:
        # A write ESPN never acknowledged may still have landed, so a roster
        # cached before it is no longer evidence of what is stored.
        http.invalidate(ROSTER_READ)
        http.invalidate(ROSTERS_READ)
    if not isinstance(payload, Mapping):
        raise EspnUnavailableError(LINEUP, "the answer named no transaction")
    filed, status = payload.get("id"), payload.get("status")
    if not isinstance(filed, str):
        raise EspnUnavailableError(LINEUP, "the answer named no transaction")
    if status is not None and status not in STANDING_STATUSES:
        raise EspnUnavailableError(LINEUP, f"ESPN filed the change {status}")
    return filed
