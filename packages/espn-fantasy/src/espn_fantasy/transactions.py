"""Transactions: what a team filed, what is outstanding, and what answered it.

Resolving a transaction never rewrites the record it resolves, so a record's
own status says the stage it was created at rather than where it stands.
"""

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum, auto
from typing import Any

_logger = logging.getLogger(__name__)

LEAGUE_PROCESSOR_MEMBER = "NightlyLeagueUpdateTaskProcessor"
"""What ESPN's own nightly job writes where a member's SWID goes. It matches no
member, so joining it against the league's members silently finds nobody."""

TRADE_PROCESSOR_MEMBER = "TradeTaskProcessor"
"""What ESPN's own trade job writes where a member's SWID goes, as on the record
it files when an offer lapses."""

EXECUTED = "EXECUTED"
"""The status of a record describing something that happened, as against one
describing a stage something passed through. A decline and a draft pick carry
it; a claim waiting on a run and an offer nobody has answered do not."""

PENDING = "PENDING"
"""The status of a record still waiting on the run or the answer that resolves
it."""

CANCELED = "CANCELED"

STANDING_STATUSES = frozenset({PENDING, EXECUTED, CANCELED})
"""The statuses ESPN's own table does not count as failures, against thirty-odd
it does. A record answering a write under any other status did not succeed,
however the request itself was answered. Absence is not one of them: a record
carrying no status key at all has been read back."""

WAIVER_CLAIM = "WAIVER"
"""The stage a waiver claim is filed under, and what carries a bid."""

TRADE_OFFER = "TRADE_PROPOSAL"
"""The stage an offer nobody has answered yet is reported at."""

TRADE_ACCEPTED = "TRADE_ACCEPT"
"""The stage an accepted trade waiting out its review window is reported at."""

TRADE_DECLINED = "TRADE_DECLINE"
"""The stage a declined offer's refusal is filed under."""

TRADE_VETO_VOTE = "TRADE_VETO"
"""The stage a team's vote to veto a trade under review is filed under, one
record per vote, stamped when it was cast. Every member reads them, a trade's
outsiders included."""

DRAFT_PICK = "DRAFT"
"""The stage a completed draft pick is filed under."""

FREE_AGENCY = 0
"""What ESPN puts where a team id goes when the player is on no team. League
team ids start at one, so this never collides with a real side."""

OFF_ROSTERS = -1
"""The destination ESPN names for a drop riding in a trade, where a drop on
its own names `FREE_AGENCY`. Both leave the player on no team."""

LEAGUE_PROCESSED = "PROCESS"
"""The execution type ESPN's own nightly job writes, and the only mark it
leaves on a record it acted on."""

WITHDRAWN = "CANCEL"
"""The execution type on an offer its proposer pulled back and on a claim its
filer cancelled. The status such a record carries is not relied on."""

MOVING_STAGES = frozenset({"FREEAGENT", WAIVER_CLAIM, TRADE_OFFER, TRADE_ACCEPTED})
"""The record stages that carry a player between teams. A decline, a veto and
an uphold are absent because each repeats the offer's own items while refusing
it, and a lineup change is absent because it moves nobody."""

ROSTER_CHANGE = "ROSTER"
"""The stage a lineup change inside the period being played is filed under, and
a drop with no add beside it. A period past the one the league is on is a
`FUTURE_ROSTER` instead."""

DROPPED = "DROP"


@dataclass(frozen=True, slots=True)
class TransactionItem:
    player_id: int
    """Negative for a defence, as everywhere else ESPN names a player."""

    action: str
    """ESPN's own token for what happened to the player. `ADD`, `DROP`, `TRADE`
    and `DRAFT` are part of a wider set."""

    from_team_id: int
    to_team_id: int
    from_lineup_slot_id: int
    to_lineup_slot_id: int


@dataclass(frozen=True, slots=True)
class Transaction:
    transaction_id: str
    """A UUID, and the identity every other record points back to."""

    team_id: int
    """The team that filed it."""

    member_id: str | None
    """The filing member's SWID. Nothing on a draft pick, which carries no
    member at all, and nothing where ESPN's own job filed the record."""

    stage: str
    """ESPN's transaction `type` token, which names the stage the view being
    read is showing rather than a property of the transaction: one id reports
    a different token in the pending view than in the history. Correlating
    records across the two on this mismatches."""

    status: str | None
    """Nothing on an acceptance record, which is the one type carrying no
    status key at all. Where present it is the stage the record was created at
    and never advances afterwards."""

    execution_type: str
    """ESPN's own token: `EXECUTE`, `CANCEL`, or the `PROCESS` its own job
    writes."""

    scoring_period: int
    bid_amount: int
    """The FAAB bid, where the league acquires that way."""

    is_league_manager: bool
    """Whether a commissioner filed it."""

    proposed_at: datetime
    expires_at: datetime | None
    """When the offer lapses, on a trade offer and on the mirror records it
    spawns, which inherit the original's rather than deriving their own. This
    is not the review deadline."""

    accepted_at: datetime | None
    """When the counterparty accepted. The review window runs from here for the
    league's configured revision hours, except that in season a window that
    would end after one of the trade's players kicks off runs to the end of the
    scoring period. `processed_at` on the pending record carries the deadline
    either way; the acceptance record carries none."""

    processed_at: datetime | None
    """When ESPN's own job acted on it or, on a record still outstanding, when
    it is due to: the run a claim waits for, or the end of a trade's review."""

    related_transaction_id: str | None
    """The record this one answers."""

    team_responses: Mapping[int, str]
    """Each team's latest action on a trade, keyed by team id: a party's
    `ACCEPTED`, and a voter's `APPROVED` or `VETOED`. It is the veto tally, and
    a team that has not voted has no key. A reader not party to the trade gets
    none of it from the history, so empty here is not a count of votes."""

    items: tuple[TransactionItem, ...]

    claim_order: int | None = None
    """Where a pending claim stands among its team's own, `1` going first, and
    nothing where ESPN reports no place."""

    @property
    def lapses_at(self) -> datetime | None:
        """When an offer nobody has answered lapses. The records an answered
        offer spawns carry its expiry, which no longer applies to them."""
        return self.expires_at if self.stage == TRADE_OFFER else None


@dataclass(frozen=True, slots=True)
class TradeInbox:
    """One team's trades, as far as the reading session can see them.

    Pending items are scoped to the session that reads them, so this is the
    reading account's own view and not the league's.
    """

    incoming: tuple[Transaction, ...]
    outgoing: tuple[Transaction, ...]
    under_review: tuple[Transaction, ...]
    """Trades this team is party to that were accepted and are waiting out the
    league's review window."""


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def _item(payload: Mapping[str, Any]) -> TransactionItem:
    return TransactionItem(
        player_id=payload["playerId"],
        action=payload["type"],
        from_team_id=payload["fromTeamId"],
        to_team_id=(
            FREE_AGENCY if payload["toTeamId"] == OFF_ROSTERS else payload["toTeamId"]
        ),
        from_lineup_slot_id=payload["fromLineupSlotId"],
        to_lineup_slot_id=payload["toLineupSlotId"],
    )


def parse_transaction(payload: Mapping[str, Any]) -> Transaction:
    """One record as ESPN sends it in any transaction view."""
    member = payload.get("memberId")
    proposed_at = _instant(payload["proposedDate"])
    if proposed_at is None:
        raise ValueError("transaction without a proposed date")
    responses = payload.get("teamActions") or {}
    return Transaction(
        transaction_id=payload["id"],
        team_id=payload["teamId"],
        member_id=None if member == LEAGUE_PROCESSOR_MEMBER else member,
        stage=payload["type"],
        status=payload.get("status"),
        execution_type=payload["executionType"],
        scoring_period=payload["scoringPeriodId"],
        bid_amount=payload["bidAmount"],
        is_league_manager=payload["isLeagueManager"],
        proposed_at=proposed_at,
        expires_at=_instant(payload.get("expirationDate")),
        accepted_at=_instant(payload.get("acceptedDate")),
        processed_at=_instant(payload.get("processDate")),
        related_transaction_id=payload.get("relatedTransactionId"),
        team_responses={int(team): answer for team, answer in responses.items()},
        items=tuple(_item(item) for item in payload.get("items") or ()),
        claim_order=payload.get("subOrder"),
    )


def _records(payloads: Any) -> tuple[Transaction, ...]:
    records = [parse_transaction(payload) for payload in payloads]
    # Position in the array is not a stated order, and a history read backwards
    # would put a decline before the offer it answers.
    records.sort(key=lambda record: record.proposed_at)
    return tuple(records)


def recorded_transactions(
    records: Iterable[Mapping[str, Any]],
) -> tuple[Transaction, ...]:
    """Records as the history keeps them, each as a transaction view sent it,
    oldest first. One that cannot be read is left out rather than failing the
    rest: the history never changes what it kept, so it would fail every read
    after it."""
    parsed = []
    for record in records:
        try:
            parsed.append(parse_transaction(record))
        except (KeyError, TypeError, ValueError) as failure:
            _logger.warning("record unread", extra={"detail": repr(failure)})
    return tuple(sorted(parsed, key=lambda one: one.proposed_at))


def parse_transactions(payload: Any) -> tuple[Transaction, ...]:
    """Build the transaction history.

    ESPN leaves the key out for a scoring period with no moves. A view it did
    not honour answers with the league's own body instead, which lists the
    teams, so a body without the key is no moves only where it has no teams.
    """
    body = payload or {}
    transactions = body.get("transactions")
    if transactions is None:
        if not body or "teams" in body:
            raise ValueError("no transactions")
        return ()
    return _records(transactions)


def parse_pending_transactions(payload: Any) -> tuple[Transaction, ...]:
    """Build what is outstanding for the reading session.

    The key is dropped entirely when nothing is pending, which is the ordinary
    state and not a failure. An empty body is not that: an address that does
    not serve this view answers with one, so accepting it would report nothing
    outstanding for a question ESPN never answered.
    """
    if payload is None:
        raise ValueError("no body")
    return _records(payload.get("pendingTransactions") or ())


class MoveStage(Enum):
    """Whether a move has happened or has only been filed.

    Filing a claim and the nightly job granting it are two separate changes
    and must not collapse into one.
    """

    PROPOSED = auto()
    EXECUTED = auto()


def moves_a_player(record: Transaction) -> bool:
    """Whether a record carries a player between teams.

    A drop with no add is filed under the stage a lineup change is, which
    moves nobody, so that stage is told apart by its items.
    """
    if record.stage == ROSTER_CHANGE:
        return any(item.action == DROPPED for item in record.items)
    return record.stage in MOVING_STAGES


def move_stage(record: Transaction) -> MoveStage | None:
    """How far a record's move has got, or nothing where it carries none.

    An acceptance is the one type carrying no status key, and ESPN's own job
    marks the record it executed by execution type rather than by advancing a
    status.
    """
    if not moves_a_player(record) or record.execution_type == WITHDRAWN:
        return None
    if record.status == EXECUTED:
        return MoveStage.EXECUTED
    if record.status == PENDING:
        return MoveStage.PROPOSED
    if record.status is None:
        return (
            MoveStage.EXECUTED
            if record.execution_type == LEAGUE_PROCESSED
            else MoveStage.PROPOSED
        )
    # An unrecognized status yields no move rather than a guessed stage.
    return None


def happened_at(record: Transaction) -> datetime:
    """When the move a record describes took place.

    On anything still outstanding the processing date is a published deadline
    rather than an event, so reading it there stamps the move in the future.
    """
    if move_stage(record) is MoveStage.EXECUTED and record.processed_at is not None:
        return record.processed_at
    return record.proposed_at


def resolutions(
    records: Sequence[Transaction],
) -> Mapping[str, tuple[Transaction, ...]]:
    """What answered each record, keyed by the record answered.

    A record absent from this mapping is one nothing has answered. That is the
    only reliable reading: an outcome creates records rather than mutating the
    one it resolves, so filtering the history on `status` alone returns offers
    that were declined, vetoed or already executed.
    """
    answers: dict[str, list[Transaction]] = {}
    for record in records:
        if record.related_transaction_id is not None:
            answers.setdefault(record.related_transaction_id, []).append(record)
    return {target: tuple(found) for target, found in answers.items()}


def waiver_claims(records: Sequence[Transaction]) -> tuple[Transaction, ...]:
    """The claims these records hold, each one once, oldest first.

    A record answering another is left out: processing a claim and cancelling
    one both write a fresh record naming it rather than touching it, so taking
    every claim-staged record would read one claim as two, and a cancellation
    carries no bid of its own. Records from more than one view can be passed
    together, an outstanding claim being carried by both.
    """
    claims = {
        record.transaction_id: record
        for record in records
        if record.stage == WAIVER_CLAIM and record.related_transaction_id is None
    }
    return tuple(sorted(claims.values(), key=lambda record: record.proposed_at))


def moves_for(record: Transaction, team_id: int) -> bool:
    return any(
        item.from_team_id == team_id or item.to_team_id == team_id
        for item in record.items
    )


def trades_under_review(pending: Iterable[Transaction]) -> tuple[Transaction, ...]:
    """Every trade in the league accepted and waiting out its review, from what
    is outstanding."""
    return tuple(
        record
        for record in pending
        if record.stage == TRADE_ACCEPTED and record.status == PENDING
    )


def trade_inbox(pending: Sequence[Transaction], *, team_id: int) -> TradeInbox:
    """Sort one team's outstanding trades out of what the session can see.

    A trade under review is visible to every team in the league, including
    teams outside it, so participation is settled by what the trade moves
    rather than by the record being present at all.
    """
    incoming: list[Transaction] = []
    outgoing: list[Transaction] = []
    under_review: list[Transaction] = []
    for record in pending:
        if record.stage == TRADE_OFFER:
            # Session scoping leaves only offers this team filed or received.
            party = outgoing if record.team_id == team_id else incoming
            party.append(record)
        elif record.stage == TRADE_ACCEPTED and moves_for(record, team_id):
            under_review.append(record)
    return TradeInbox(
        incoming=tuple(incoming),
        outgoing=tuple(outgoing),
        under_review=tuple(under_review),
    )
