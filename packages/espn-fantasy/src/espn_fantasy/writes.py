"""Semantic writes: what one puts on the wire, and what a refusal of it meant."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto

from .draft import parse_draft_board
from .league import BENCH_SLOT, INJURED_RESERVE_SLOT
from .reads import BEFORE_WRITE_MAX_AGE, _parsed, read_roster, read_rosters
from .reads import DRAFT_BOARD as BOARD_READ
from .reads import PENDING_TRANSACTIONS as PENDING_READ
from .reads import ROSTER as ROSTER_READ
from .reads import ROSTERS as ROSTERS_READ
from .reads import TRANSACTIONS as TRANSACTIONS_READ
from .transactions import (
    STANDING_STATUSES,
    TRADE_ACCEPTED,
    TRADE_DECLINED,
    TRADE_OFFER,
)
from .transport import (
    EspnCooldownError,
    EspnErrorEnvelope,
    EspnHttpClient,
    EspnStatusError,
    EspnUnavailableError,
)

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
"""The item type that moves a player between slots."""


class LineupWriteRefusal(StrEnum):
    """Why a lineup write did not land."""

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

    Only the types there is evidence for are named. The status covers several
    conditions at once here, so nothing is inferred from it.
    """
    if error.error is None or error.error.error_type is None:
        return LineupWriteRefusal.UNCLASSIFIED
    return _LINEUP_REFUSAL_BY_TYPE.get(
        error.error.error_type, LineupWriteRefusal.UNCLASSIFIED
    )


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

    Each move carries the slot the player is leaving, so the roster is read
    fresh here: a stale reading describes a lineup that has since moved.
    Nothing is checked for legality: the placements come from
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
    # reads as two players in a slot that holds one.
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

    This amends rather than replaces: a player no item names keeps the slot he
    holds, so the payload carries only what changes.

    The id is what the transaction history reports the change under.
    """
    reached_espn = True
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
    except EspnCooldownError:
        reached_espn = False
        raise
    finally:
        if reached_espn:
            # A write ESPN never acknowledged may still have landed, so a
            # roster cached before it is no longer evidence of what is stored.
            http.invalidate(ROSTER_READ)
            http.invalidate(ROSTERS_READ)
    record = payload if isinstance(payload, Mapping) else {}
    filed, status = record.get("id"), record.get("status")
    if not isinstance(filed, str):
        raise EspnUnavailableError(LINEUP, "the answer named no transaction")
    if status is not None and status not in STANDING_STATUSES:
        raise EspnUnavailableError(LINEUP, f"ESPN filed the change {status}")
    return filed


TRADE_PROPOSE = "trade_propose"
TRADE_CANCEL = "trade_cancel"
TRADE_ACCEPT = "trade_accept"
TRADE_REJECT = "trade_reject"

TRADE_ITEM = "TRADE"
"""The item type that moves a player between two rosters."""

REFUSAL_IN_A_SUCCESSFUL_ANSWER = 200
"""What a refusal ESPN reports inside an otherwise successful answer carries as
its status, since the answer that carried it succeeded."""


class TradeWriteRefusal(StrEnum):
    """Why a trade write did not land."""

    ROSTER_LIMIT = auto()
    """More players of a position than the league rosters. The receiving side
    is the one that breaches it, so this answers an acceptance as readily as an
    offer."""

    NOT_TEAM_OWNER = auto()
    NOT_FOUND = auto()
    """ESPN's type for this names no part of the address, so the offer being
    named, the team and the league are all still candidates. A cancel that
    sends the wrong field lands here rather than reporting a bad request."""

    UNCLASSIFIED = auto()
    """The type space for these writes is uncharacterized, so most refusals
    land here and ESPN's own message is what says why."""


_TRADE_REFUSAL_BY_TYPE = {
    "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED": TradeWriteRefusal.ROSTER_LIMIT,
    "AUTH_UNAUTHORIZED_FOR_TEAM": TradeWriteRefusal.NOT_TEAM_OWNER,
    "GENERAL_NOT_FOUND": TradeWriteRefusal.NOT_FOUND,
}


def classify_trade_write_refusal(error: EspnStatusError) -> TradeWriteRefusal:
    """Why ESPN refused a trade write.

    Only the types there is evidence for are named. The position limit was
    seen refusing an acceptance here; the other two were seen on other writes.
    Nothing is inferred from the status, which covers several conditions at
    once.
    """
    if error.error is None or error.error.error_type is None:
        return TradeWriteRefusal.UNCLASSIFIED
    return _TRADE_REFUSAL_BY_TYPE.get(
        error.error.error_type, TradeWriteRefusal.UNCLASSIFIED
    )


@dataclass(frozen=True, slots=True)
class TradeItem:
    """One player crossing between two rosters."""

    player_id: int
    from_team_id: int
    to_team_id: int
    from_lineup_slot_id: int
    """The slot he holds on the roster he leaves, read for this submission."""


async def plan_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    counterparty_team_id: int,
    sends: Sequence[int],
    receives: Sequence[int],
) -> tuple[TradeItem, ...]:
    """What offering this exchange would move, against both rosters now.

    Each item has to name the roster its player is leaving and the slot he
    holds there, so both rosters are read here rather than taken from the
    caller: a player named on the wrong side would otherwise be offered as
    though the other team held him. A player neither side holds cannot be
    placed at all and is refused.

    Nothing is checked for legality. A locked player, a passed deadline and a
    package the league does not allow are all ESPN's to refuse.
    """
    if team_id == counterparty_team_id:
        raise ValueError("a trade needs two teams")
    if not sends and not receives:
        raise ValueError("a trade moves at least one player")
    rosters = await read_rosters(
        http, season=season, league_id=league_id, max_age=BEFORE_WRITE_MAX_AGE
    )
    held = {
        roster.team_id: {
            entry.player.player_id: entry.lineup_slot_id for entry in roster.entries
        }
        for roster in rosters
    }
    items: list[TradeItem] = []
    for owner, receiver, players in (
        (team_id, counterparty_team_id, sends),
        (counterparty_team_id, team_id, receives),
    ):
        roster = held.get(owner)
        if roster is None:
            raise ValueError(f"no team {owner} in this league")
        for player_id in players:
            slot = roster.get(player_id)
            if slot is None:
                raise ValueError(f"team {owner} is not holding player {player_id}")
            items.append(
                TradeItem(
                    player_id=player_id,
                    from_team_id=owner,
                    to_team_id=receiver,
                    from_lineup_slot_id=slot,
                )
            )
    named = [item.player_id for item in items]
    twice = sorted({player_id for player_id in named if named.count(player_id) > 1})
    if twice:
        raise ValueError(f"named twice: {twice}")
    return tuple(items)


def _filed(operation: str, payload: object) -> str | None:
    """The transaction id ESPN answered a write with, where it named one.

    A trade answer that names none is not an unknown outcome: ESPN took the
    write and said so, and the record is readable from the pending view under
    an id this never saw.

    An answer naming a status ESPN's own table counts as a failure is a write
    that did not land, however the request itself was answered, so it is
    raised as the refusal it is rather than as an unknown outcome. It travels
    as a status error carrying the code ESPN answered with, because what makes
    it a refusal is the body rather than the code.
    """
    record = payload if isinstance(payload, Mapping) else {}
    status = record.get("status")
    if status is not None and status not in STANDING_STATUSES:
        raise EspnStatusError(
            operation,
            REFUSAL_IN_A_SUCCESSFUL_ANSWER,
            EspnErrorEnvelope((f"ESPN filed the write {status}",), None),
        )
    filed = record.get("id")
    return filed if isinstance(filed, str) else None


async def _post_transaction(
    http: EspnHttpClient,
    *,
    operation: str,
    season: int,
    league_id: int,
    body: Mapping[str, object],
) -> str | None:
    reached_espn = True
    try:
        payload = await http.post_json(
            operation=operation,
            url=(
                f"{WRITES_BASE}/seasons/{season}/segments/0"
                f"/leagues/{league_id}/transactions/"
            ),
            json_body=dict(body),
        )
    except EspnCooldownError:
        reached_espn = False
        raise
    finally:
        if reached_espn:
            # A write ESPN never acknowledged may still have landed, so what
            # was cached before it is no longer evidence of what is stored.
            # The rosters go with the transaction views because a player named
            # in an outstanding trade reads as trade locked, which every one of
            # these actions starts or ends.
            for dataset in (PENDING_READ, TRANSACTIONS_READ, ROSTER_READ, ROSTERS_READ):
                http.invalidate(dataset)
    return _filed(operation, payload)


async def propose_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    counterparty_team_id: int,
    scoring_period: int,
    member_id: str,
    items: Sequence[TradeItem],
) -> str | None:
    """Offer exactly these players to the other team, and return the offer's id.

    The offer stands until the counterparty answers it or ESPN expires it,
    which it has been observed to do 48 hours after it is made.
    """
    return await _post_transaction(
        http,
        operation=TRADE_PROPOSE,
        season=season,
        league_id=league_id,
        body={
            "isLeagueManager": False,
            "teamId": team_id,
            "memberId": member_id,
            "type": TRADE_OFFER,
            "executionType": "EXECUTE",
            "scoringPeriodId": scoring_period,
            "items": [
                {
                    "playerId": item.player_id,
                    "type": TRADE_ITEM,
                    "fromTeamId": item.from_team_id,
                    "toTeamId": item.to_team_id,
                    "fromLineupSlotId": item.from_lineup_slot_id,
                    "toLineupSlotId": BENCH_SLOT,
                }
                for item in items
            ],
        },
    )


async def cancel_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
) -> str | None:
    """Withdraw an offer this team made, and return the record ESPN filed.

    The withdrawal is the proposal's own type sent back with a cancelling
    execution, naming the offer through `relatedTransactionId`. The offer's
    items are not sent: ESPN has been observed not to require them back.
    """
    return await _post_transaction(
        http,
        operation=TRADE_CANCEL,
        season=season,
        league_id=league_id,
        body={
            "isLeagueManager": False,
            "teamId": team_id,
            "memberId": member_id,
            "type": TRADE_OFFER,
            "executionType": "CANCEL",
            "scoringPeriodId": scoring_period,
            "relatedTransactionId": transaction_id,
            "items": [],
        },
    )


async def accept_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
) -> str | None:
    """Accept an offer made to this team, and return the record ESPN filed.

    Accepting is not executing. The trade then waits out the league's review
    window, and the rosters do not move until it ends.
    """
    return await _post_transaction(
        http,
        operation=TRADE_ACCEPT,
        season=season,
        league_id=league_id,
        body={
            "isLeagueManager": False,
            "teamId": team_id,
            "memberId": member_id,
            "type": TRADE_ACCEPTED,
            "executionType": "EXECUTE",
            "scoringPeriodId": scoring_period,
            "relatedTransactionId": transaction_id,
            "items": [],
        },
    )


async def reject_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
) -> str | None:
    """Decline an offer made to this team, and return the record ESPN filed.

    Declining does not touch the offer it declines, which goes on reading
    pending in the history indefinitely. What settles it is this record
    pointing back at it.

    ESPN also accepts a `comment` on a decline, which reaches the counterparty
    as free prose. Nothing here sends one.
    """
    return await _post_transaction(
        http,
        operation=TRADE_REJECT,
        season=season,
        league_id=league_id,
        body={
            "isLeagueManager": False,
            "teamId": team_id,
            "memberId": member_id,
            "type": TRADE_DECLINED,
            "executionType": "EXECUTE",
            "scoringPeriodId": scoring_period,
            "relatedTransactionId": transaction_id,
            "items": [],
        },
    )
