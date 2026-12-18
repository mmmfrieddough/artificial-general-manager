"""Semantic writes: what one puts on the wire, and what a refusal of it meant."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Literal

from .draft import parse_draft_board
from .league import BENCH_SLOT
from .reads import ACTIVITY as ACTIVITY_READ
from .reads import (
    BEFORE_WRITE_MAX_AGE,
    _parsed,
    read_pending_transactions,
    read_roster,
    read_rosters,
)
from .reads import DRAFT_BOARD as BOARD_READ
from .reads import PENDING_TRANSACTIONS as PENDING_READ
from .reads import PLAYERS as PLAYERS_READ
from .reads import ROSTER as ROSTER_READ
from .reads import ROSTERS as ROSTERS_READ
from .reads import TRANSACTIONS as TRANSACTIONS_READ
from .rosters import Roster
from .transactions import (
    DROPPED,
    FREE_AGENCY,
    OFF_ROSTERS,
    PENDING,
    ROSTER_CHANGE,
    STANDING_STATUSES,
    TRADE_ACCEPTED,
    TRADE_DECLINED,
    TRADE_OFFER,
    WAIVER_CLAIM,
    WITHDRAWN,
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


LINEUP_ITEM = "LINEUP"
"""The item type that moves a player between slots."""


class LineupWriteRefusal(StrEnum):
    """Why a lineup write did not land."""

    SLOT_FULL = auto()
    """More players in a slot than the league seats there."""

    OVER_POSITION_LIMIT = auto()
    """The roster holds more players of a position than the league allows,
    which ESPN refuses any lineup change for until drops there, or a move into
    injured reserve, bring it back within."""

    NOT_TEAM_OWNER = auto()
    NOT_FOUND = auto()
    UNCLASSIFIED = auto()
    """The type space for this write is uncharacterized, so most refusals land
    here and ESPN's own message is what says why."""


_LINEUP_REFUSAL_BY_TYPE = {
    "TRAN_ROSTER_SLOT_LIMIT_EXCEEDED": LineupWriteRefusal.SLOT_FULL,
    "TRAN_ROSTER_SLOT_LIMIT_EXCEEDED_LM": LineupWriteRefusal.SLOT_FULL,
    "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED": LineupWriteRefusal.OVER_POSITION_LIMIT,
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


async def plan_slot_moves(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    destinations: Mapping[int, int],
) -> tuple[LineupMove, ...]:
    """What moving each of these players to his slot would send, against the
    roster now.

    `destinations` names each player to move against the slot he is to hold,
    injured reserve and the bench among them. Nobody else moves, and a player
    already in his slot is left out. ESPN weighs one transaction's items
    together rather than in turn, so they keep the order given.

    The slot each player leaves is read fresh: a stale reading describes a
    lineup that has since moved. Nothing is checked for legality: ESPN refuses
    what it does not allow.
    """
    roster = await read_roster(
        http,
        season=season,
        league_id=league_id,
        team_id=team_id,
        max_age=BEFORE_WRITE_MAX_AGE,
    )
    held = {entry.player.player_id: entry.lineup_slot_id for entry in roster.entries}
    unrostered = sorted(set(destinations) - set(held))
    if unrostered:
        raise ValueError(f"not on this roster: {unrostered}")
    return tuple(
        LineupMove(player_id=player_id, from_slot_id=held[player_id], to_slot_id=slot)
        for player_id, slot in destinations.items()
        if held[player_id] != slot
    )


async def _post_transaction(
    http: EspnHttpClient,
    *,
    operation: str,
    season: int,
    league_id: int,
    body: object,
    invalidates: Sequence[str],
    path: str = "transactions/",
) -> object:
    """Send one transaction and return ESPN's answer to it.

    `invalidates` is what the write may have changed. A cooldown never reached
    ESPN, so it leaves the cache alone; everything else may have landed
    whatever the client saw, which makes what was cached before it no longer
    evidence of what is stored.
    """
    reached_espn = True
    try:
        return await http.post_json(
            operation=operation,
            url=(
                f"{WRITES_BASE}/seasons/{season}/segments/0/leagues/{league_id}/{path}"
            ),
            json_body=body,
        )
    except EspnCooldownError:
        reached_espn = False
        raise
    finally:
        if reached_espn:
            for dataset in invalidates:
                http.invalidate(dataset)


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
    payload = await _post_transaction(
        http,
        operation=LINEUP,
        season=season,
        league_id=league_id,
        body={
            "isLeagueManager": False,
            "teamId": team_id,
            "memberId": member_id,
            "type": ROSTER_CHANGE,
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
        invalidates=(ROSTER_READ, ROSTERS_READ),
    )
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
"""The status such a refusal carries, the answer that held it having
succeeded."""


class TradeWriteRefusal(StrEnum):
    """Why a trade write did not land."""

    ROSTER_LIMIT = auto()
    """More players of a position than the league allows on the roster a side
    would be left with, counted over the whole roster: the proposer's when it
    offers and the accepter's when it accepts, so a side already over a limit
    is refused a trade at any position."""

    NOT_TEAM_OWNER = auto()
    NOT_FOUND = auto()
    """ESPN's type for this names no part of the address, so the offer being
    named, the team and the league are all still candidates."""

    DEADLINE_PASSED = auto()
    """ESPN answers every trade write this way once the league's trade
    deadline passes, a withdrawal, a decline and a league manager's veto
    included."""

    UNCLASSIFIED = auto()
    """The type space for these writes is uncharacterized, so most refusals
    land here and ESPN's own message is what says why."""


_TRADE_REFUSAL_BY_TYPE = {
    "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED": TradeWriteRefusal.ROSTER_LIMIT,
    "AUTH_UNAUTHORIZED_FOR_TEAM": TradeWriteRefusal.NOT_TEAM_OWNER,
    "GENERAL_NOT_FOUND": TradeWriteRefusal.NOT_FOUND,
    "TRAN_TRADE_DEADLINE_PASSED": TradeWriteRefusal.DEADLINE_PASSED,
}


def classify_trade_write_refusal(error: EspnStatusError) -> TradeWriteRefusal:
    """Why ESPN refused a trade write.

    Only the types there is evidence for are named. The status covers several
    conditions at once here, so nothing is inferred from it.
    """
    if error.error is None or error.error.error_type is None:
        return TradeWriteRefusal.UNCLASSIFIED
    return _TRADE_REFUSAL_BY_TYPE.get(
        error.error.error_type, TradeWriteRefusal.UNCLASSIFIED
    )


@dataclass(frozen=True, slots=True)
class TradeItem:
    """One player a trade moves: across to the other roster, or off his own."""

    player_id: int
    from_team_id: int
    to_team_id: int
    """`OFF_ROSTERS` for a drop."""

    from_lineup_slot_id: int
    """The slot he holds on the roster he leaves, read for this submission."""

    action: str = TRADE_ITEM
    """`TRADE_ITEM`, or `DROPPED` for a player his own side lets go. A drop
    executes with the trade and only then."""


def _held(roster: Roster) -> dict[int, int]:
    return {entry.player.player_id: entry.lineup_slot_id for entry in roster.entries}


def _drop_items(
    team_id: int, held: Mapping[int, int], drops: Sequence[int]
) -> list[TradeItem]:
    items = []
    for player_id in drops:
        slot = held.get(player_id)
        if slot is None:
            raise ValueError(f"team {team_id} is not holding player {player_id}")
        items.append(
            TradeItem(
                player_id=player_id,
                from_team_id=team_id,
                to_team_id=OFF_ROSTERS,
                from_lineup_slot_id=slot,
                action=DROPPED,
            )
        )
    return items


async def plan_trade(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    counterparty_team_id: int,
    sends: Sequence[int],
    receives: Sequence[int],
    drops: Sequence[int] = (),
) -> tuple[TradeItem, ...]:
    """What offering this exchange would move, against both rosters now.

    `drops` are the proposer's own players, let go as part of the trade.

    Each item has to name the roster its player is leaving and the slot he
    holds there, so both rosters are read here rather than taken from the
    caller: a player named on the wrong side would otherwise be offered as
    though the other team held him.

    Nothing is checked for legality. A locked player, a passed deadline and a
    package the league does not allow are all ESPN's to refuse.
    """
    if team_id == counterparty_team_id:
        raise ValueError("a trade needs two teams")
    named = [*sends, *receives, *drops]
    if not sends and not receives:
        raise ValueError("a trade moves at least one player")
    twice = sorted({player_id for player_id in named if named.count(player_id) > 1})
    if twice:
        raise ValueError(f"named twice: {twice}")
    rosters = await read_rosters(
        http, season=season, league_id=league_id, max_age=BEFORE_WRITE_MAX_AGE
    )
    held = {roster.team_id: _held(roster) for roster in rosters}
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
    items.extend(_drop_items(team_id, held[team_id], drops))
    return tuple(items)


async def plan_drops(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    drops: Sequence[int],
) -> tuple[TradeItem, ...]:
    """The drops an acceptance would carry, against this team's roster now.

    Each has to name the slot its player is leaving, so the roster is read
    fresh here.
    """
    twice = sorted({player_id for player_id in drops if drops.count(player_id) > 1})
    if twice:
        raise ValueError(f"named twice: {twice}")
    roster = await read_roster(
        http,
        season=season,
        league_id=league_id,
        team_id=team_id,
        max_age=BEFORE_WRITE_MAX_AGE,
    )
    return tuple(_drop_items(team_id, _held(roster), drops))


def _filed(operation: str, payload: object) -> str | None:
    """The transaction id ESPN answered a write with, where it named one.

    An answer naming none is not an unknown outcome: ESPN took the write and
    said so, and the record is readable under an id this never saw. An answer
    naming a status ESPN's own table counts as a failure is a write that did not
    land, so it is raised as the refusal it is.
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


TRADE_INVALIDATES = (PENDING_READ, TRANSACTIONS_READ, ROSTER_READ, ROSTERS_READ)
"""What any trade action may have changed. The rosters are in it because a
player named in an outstanding trade reads as trade locked, which every one of
these actions starts or ends."""


def _trade_item(item: TradeItem) -> dict[str, int | str]:
    return {
        "playerId": item.player_id,
        "type": item.action,
        "fromTeamId": item.from_team_id,
        "toTeamId": item.to_team_id,
        "fromLineupSlotId": item.from_lineup_slot_id,
        # ESPN ignores this for a traded player and seats him itself.
        "toLineupSlotId": OFF_ROSTER_SLOT if item.action == DROPPED else BENCH_SLOT,
    }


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
    return _filed(
        TRADE_PROPOSE,
        await _post_transaction(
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
                "items": [_trade_item(item) for item in items],
            },
            invalidates=TRADE_INVALIDATES,
        ),
    )


type TradeAnswer = Literal["accept", "reject", "cancel"]

_ANSWERS: Mapping[TradeAnswer, tuple[str, str, str]] = {
    "accept": (TRADE_ACCEPT, TRADE_ACCEPTED, "EXECUTE"),
    "reject": (TRADE_REJECT, TRADE_DECLINED, "EXECUTE"),
    # Withdrawing is the proposal's own stage sent back with a cancelling run.
    "cancel": (TRADE_CANCEL, TRADE_OFFER, "CANCEL"),
}


async def answer_trade(
    http: EspnHttpClient,
    *,
    action: TradeAnswer,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
    drops: Sequence[TradeItem] = (),
) -> str | None:
    """Answer an outstanding offer, and return the record ESPN filed.

    `drops` ride on an acceptance, as `plan_drops` names them.

    The offer is named through `relatedTransactionId` rather than `id`, which
    is the field ESPN reports as null when a write sends the wrong one. Its
    items are not sent back: ESPN has been observed not to require them.

    None of these touches the offer it answers, which goes on reading pending
    in the history for good. What settles it is the record filed here pointing
    back at it.

    Accepting is not executing. The trade then waits out the league's review
    window, and the rosters do not move until it ends.
    """
    operation, stage, execution = _ANSWERS[action]
    return _filed(
        operation,
        await _post_transaction(
            http,
            operation=operation,
            season=season,
            league_id=league_id,
            body={
                "isLeagueManager": False,
                "teamId": team_id,
                "memberId": member_id,
                "type": stage,
                "executionType": execution,
                "scoringPeriodId": scoring_period,
                "relatedTransactionId": transaction_id,
                "items": [_trade_item(item) for item in drops],
            },
            invalidates=TRADE_INVALIDATES,
        ),
    )


ROSTER_MOVE = "roster_move"
CLAIM = "waiver_claim_write"

FREE_AGENT_TRANSACTION = "FREEAGENT"
"""ESPN's transaction type for taking a free agent, with or without a drop
beside him. It refuses one carrying a drop alone, which goes as a `ROSTER`
transaction instead."""

ADD_ITEM = "ADD"

OFF_ROSTER_SLOT = -1
"""ESPN's slot id for the side of an add or a drop that is on no roster."""


class AcquisitionWriteRefusal(StrEnum):
    """Why an add, a drop, or a claim did not land."""

    NOT_ON_WAIVERS = auto()
    """A claim on a player who is not on waivers, a free agent included."""

    OVER_BUDGET = auto()
    BELOW_MINIMUM_BID = auto()
    OVER_POSITION_LIMIT = auto()
    """More players of a position than the league allows on the roster this
    would leave, refused when filed. A drop at that position in the same move
    clears it."""

    NOT_TEAM_OWNER = auto()
    NOT_FOUND = auto()
    UNCLASSIFIED = auto()
    """The type space for these writes is uncharacterized, so most refusals
    land here and ESPN's own message is what says why."""


_ACQUISITION_REFUSAL_BY_TYPE = {
    "TRAN_PLAYER_NOT_WAIVERS": AcquisitionWriteRefusal.NOT_ON_WAIVERS,
    "TRAN_ACQUISITION_BUDGET_EXCEEDED": AcquisitionWriteRefusal.OVER_BUDGET,
    "TRAN_ACQUISITION_BUDGET_MINIMUM": AcquisitionWriteRefusal.BELOW_MINIMUM_BID,
    "TRAN_ROSTER_POSITION_LIMIT_EXCEEDED": AcquisitionWriteRefusal.OVER_POSITION_LIMIT,
    "AUTH_UNAUTHORIZED_FOR_TEAM": AcquisitionWriteRefusal.NOT_TEAM_OWNER,
    "GENERAL_NOT_FOUND": AcquisitionWriteRefusal.NOT_FOUND,
}


def classify_acquisition_write_refusal(
    error: EspnStatusError,
) -> AcquisitionWriteRefusal:
    """Why ESPN refused an add, a drop, or a claim.

    Only the types there is evidence for are named. The status covers several
    conditions at once here, so nothing is inferred from it.
    """
    if error.error is None or error.error.error_type is None:
        return AcquisitionWriteRefusal.UNCLASSIFIED
    return _ACQUISITION_REFUSAL_BY_TYPE.get(
        error.error.error_type, AcquisitionWriteRefusal.UNCLASSIFIED
    )


@dataclass(frozen=True, slots=True)
class RosterMove:
    """A player taken on, one let go, or both as one transaction."""

    add: int | None
    drop: int | None
    drop_from_slot_id: int | None
    """The slot the dropped player holds, read for this submission. Nothing
    where nobody is dropped."""


async def plan_roster_move(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    add: int | None,
    drop: int | None,
) -> RosterMove:
    """What taking `add` and letting `drop` go would send, against the roster now.

    A drop has to name the slot its player is leaving, so the roster is read
    fresh here whenever there is one: a stale reading names a slot he has
    since moved out of. An add alone carries no state of this team's and reads
    nothing.

    Nothing is checked for legality. A player somebody else holds, a full
    roster and a locked player are all ESPN's to refuse.
    """
    if add is None and drop is None:
        raise ValueError("a roster move adds or drops at least one player")
    if add == drop:
        raise ValueError(f"player {add} is both added and dropped")
    if drop is None:
        return RosterMove(add=add, drop=None, drop_from_slot_id=None)
    roster = await read_roster(
        http,
        season=season,
        league_id=league_id,
        team_id=team_id,
        max_age=BEFORE_WRITE_MAX_AGE,
    )
    held = {entry.player.player_id: entry.lineup_slot_id for entry in roster.entries}
    if drop not in held:
        raise ValueError(f"not on this roster: {drop}")
    return RosterMove(add=add, drop=drop, drop_from_slot_id=held[drop])


def _move_items(team_id: int, move: RosterMove) -> list[dict[str, int | str | None]]:
    items: list[dict[str, int | str | None]] = []
    if move.add is not None:
        items.append(
            {
                "playerId": move.add,
                "type": ADD_ITEM,
                "fromTeamId": FREE_AGENCY,
                "toTeamId": team_id,
                "fromLineupSlotId": OFF_ROSTER_SLOT,
                "toLineupSlotId": BENCH_SLOT,
            }
        )
    if move.drop is not None:
        items.append(
            {
                "playerId": move.drop,
                "type": DROPPED,
                "fromTeamId": team_id,
                "toTeamId": FREE_AGENCY,
                "fromLineupSlotId": move.drop_from_slot_id,
                "toLineupSlotId": OFF_ROSTER_SLOT,
            }
        )
    return items


ACQUISITION_INVALIDATES = (
    ROSTER_READ,
    ROSTERS_READ,
    PLAYERS_READ,
    PENDING_READ,
    TRANSACTIONS_READ,
    ACTIVITY_READ,
)
"""What an add, a drop or a claim may have changed. The player pool is in it
because a player's own status moves with the roster that takes or releases
him."""


async def _send_move(
    http: EspnHttpClient,
    *,
    operation: str,
    transaction_type: str,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    move: RosterMove,
    bid: Mapping[str, int] | None = None,
) -> str | None:
    return _filed(
        operation,
        await _post_transaction(
            http,
            operation=operation,
            season=season,
            league_id=league_id,
            body={
                "isLeagueManager": False,
                "teamId": team_id,
                "memberId": member_id,
                "type": transaction_type,
                "executionType": "EXECUTE",
                "scoringPeriodId": scoring_period,
                **(bid or {}),
                "items": _move_items(team_id, move),
            },
            invalidates=ACQUISITION_INVALIDATES,
        ),
    )


async def write_roster_move(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    move: RosterMove,
) -> str | None:
    """Take a free agent, drop a player, or both at once, and return the record.

    This executes at once rather than waiting on a waiver run: a player on
    waivers is not taken this way, and ESPN refuses him.
    """
    return await _send_move(
        http,
        operation=ROSTER_MOVE,
        transaction_type=(
            ROSTER_CHANGE if move.add is None else FREE_AGENT_TRANSACTION
        ),
        season=season,
        league_id=league_id,
        team_id=team_id,
        scoring_period=scoring_period,
        member_id=member_id,
        move=move,
    )


async def file_waiver_claim(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    move: RosterMove,
    bid: int,
) -> str | None:
    """Claim a player on waivers, with a drop beside him where one is named.

    The claim waits for the next waiver run, and nothing moves until it does.
    `bid` is the FAAB bid, and `0` where the league bids nothing; ESPN holds a
    bid against no budget until the run settles the claim.
    """
    return await _send_move(
        http,
        operation=CLAIM,
        transaction_type=WAIVER_CLAIM,
        season=season,
        league_id=league_id,
        team_id=team_id,
        scoring_period=scoring_period,
        member_id=member_id,
        move=move,
        bid={"bidAmount": bid},
    )


CLAIM_CANCEL = "waiver_claim_cancel"
CLAIM_ORDER = "waiver_claim_order"


async def cancel_waiver_claim(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int,
    member_id: str,
    transaction_id: str,
) -> str | None:
    """Withdraw one of this team's pending claims, and return the record filed.

    The claim is named through `relatedTransactionId`, as an offer is, and
    stays in the history as it was filed; the record filed here is what says it
    was withdrawn. The team's claims behind it each move up one place.
    """
    return _filed(
        CLAIM_CANCEL,
        await _post_transaction(
            http,
            operation=CLAIM_CANCEL,
            season=season,
            league_id=league_id,
            body={
                "isLeagueManager": False,
                "teamId": team_id,
                "memberId": member_id,
                "type": WAIVER_CLAIM,
                "executionType": WITHDRAWN,
                "scoringPeriodId": scoring_period,
                "relatedTransactionId": transaction_id,
                "items": [],
            },
            invalidates=(PENDING_READ, TRANSACTIONS_READ, ACTIVITY_READ),
        ),
    )


async def check_claim_order(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    transaction_ids: Sequence[str],
) -> None:
    """Check `transaction_ids` names every pending claim of this team once.

    ESPN takes the order whole, one place per claim, so the claims are read
    fresh here: a list leaving one out would give two claims the same place,
    and one naming a claim since processed or withdrawn orders nothing.
    """
    pending = await read_pending_transactions(
        http, season=season, league_id=league_id, max_age=BEFORE_WRITE_MAX_AGE
    )
    held = {
        record.transaction_id
        for record in pending
        if record.stage == WAIVER_CLAIM
        and record.team_id == team_id
        and record.status == PENDING
    }
    named = list(transaction_ids)
    twice = sorted({claim for claim in named if named.count(claim) > 1})
    if twice:
        raise ValueError(f"named twice: {twice}")
    unknown = sorted(set(named) - held)
    if unknown:
        raise ValueError(f"not a pending claim of this team: {unknown}")
    missing = sorted(held - set(named))
    if missing:
        raise ValueError(
            f"an order names every pending claim, and leaves out {missing}"
        )


async def write_claim_order(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    transaction_ids: Sequence[str],
) -> None:
    """Set the order this team's pending claims are tried in, first claim first.

    ESPN answers with the claims in their new places but without their ids, so
    what it stored is read back from the pending claims rather than from here.
    """
    await _post_transaction(
        http,
        operation=CLAIM_ORDER,
        season=season,
        league_id=league_id,
        body=[
            {"id": transaction_id, "subOrder": place}
            for place, transaction_id in enumerate(transaction_ids, start=1)
        ],
        invalidates=(PENDING_READ,),
        path=f"teams/{team_id}/pendingTransactions",
    )
