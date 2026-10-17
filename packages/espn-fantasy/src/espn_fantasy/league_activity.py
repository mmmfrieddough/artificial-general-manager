"""What became of each transaction, one row per transaction.

Resolving a transaction writes new records naming it rather than changing it,
so its outcome is read from the records that answered it. A trade between two
other teams leaves this account only answers that name no players, and the
activity feed supplies them.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from .activity import ACCEPTED, TRADE_EXECUTED, VETOED, ActivityTopic
from .transactions import (
    CANCELED,
    DRAFT_PICK,
    EXECUTED,
    ROSTER_CHANGE,
    TRADE_ACCEPTED,
    TRADE_DECLINED,
    TRADE_OFFER,
    TRADE_PROCESSOR_MEMBER,
    TRADE_VETO_VOTE,
    WAIVER_CLAIM,
    WITHDRAWN,
    Transaction,
    TransactionItem,
    happened_at,
    moves_a_player,
    resolutions,
)

KINDS: Mapping[str, str] = {
    "FREEAGENT": "add_drop",
    WAIVER_CLAIM: "waiver_claim",
    TRADE_OFFER: "trade",
    ROSTER_CHANGE: "lineup",
    DRAFT_PICK: "draft",
}
"""The kind of row each root stage makes. A lineup change's stage also files a
drop with no add, which is an `add_drop`."""

FAILED_PREFIX = "FAILED"
"""What every status ESPN gives a claim that did not go through starts with."""

_ONE_ACT = timedelta(seconds=2)
"""How far apart an acceptance's record and its feed message can be stamped.
One act writes both, the message tens of milliseconds after the record."""


@dataclass(frozen=True, slots=True)
class VetoVote:
    team_id: int
    at: datetime


@dataclass(frozen=True, slots=True)
class Activity:
    """One transaction and what became of it, before its players are named."""

    transaction_id: str
    kind: str
    record: Transaction
    """The root, or where the root was not read, the answer standing in for
    it. Either carries the filing team, the period and the moves."""

    outcome: str
    detail: str | None = None
    settled_at: datetime | None = None
    due_at: datetime | None = None
    accepted_at: datetime | None = None
    veto_votes: tuple[VetoVote, ...] = ()

    @property
    def latest(self) -> datetime:
        """When anything last happened to it."""
        return max(
            (
                self.record.proposed_at,
                *(moment for moment in (self.settled_at, self.accepted_at) if moment),
                *(vote.at for vote in self.veto_votes),
            )
        )


@dataclass(frozen=True, slots=True)
class _FeedTrade:
    """One trade event as the feed files it, every player it moves."""

    at: datetime
    event: str
    items: tuple[TransactionItem, ...]

    @property
    def players(self) -> frozenset[int]:
        return frozenset(item.player_id for item in self.items)


def _as_recorded(
    record: Transaction, said_by: Transaction, *, kind: str, transaction_id: str
) -> Activity:
    """A row whose outcome is ESPN's own status on `said_by`, for a record
    nothing here reads a lifecycle into."""
    outcome = (said_by.status or "unknown").lower()
    return Activity(
        transaction_id=transaction_id,
        kind=kind,
        record=record,
        outcome=outcome,
        settled_at=None if outcome == "pending" else happened_at(said_by),
    )


def _claim(
    claim: Transaction, answers: Sequence[Transaction], *, transaction_id: str
) -> Activity:
    def settled(
        outcome: str, answer: Transaction, detail: str | None = None
    ) -> Activity:
        return Activity(
            transaction_id=transaction_id,
            kind="waiver_claim",
            record=claim,
            outcome=outcome,
            detail=detail,
            settled_at=happened_at(answer),
        )

    for answer in answers:
        if answer.execution_type == WITHDRAWN:
            return settled("canceled", answer)
        if answer.status == EXECUTED:
            return settled("granted", answer)
        if answer.status is not None and answer.status.startswith(FAILED_PREFIX):
            return settled("failed", answer, detail=answer.status)
    if answers:
        return _as_recorded(
            claim, answers[-1], kind="waiver_claim", transaction_id=transaction_id
        )
    return Activity(
        transaction_id=transaction_id,
        kind="waiver_claim",
        record=claim,
        outcome="pending",
        due_at=claim.processed_at,
    )


def offer_ending(mirror: Transaction) -> str:
    """How an offer nobody accepted ended, from the canceled copy that ended it.
    ESPN's trade job writes the copy when the offer lapses, and when it cancels
    one for some other reason before then."""
    if mirror.member_id != TRADE_PROCESSOR_MEMBER:
        return "withdrawn"
    expired = mirror.expires_at is not None and mirror.proposed_at >= mirror.expires_at
    return "lapsed" if expired else "canceled"


def _trade(
    offer: Transaction, answers: Sequence[Transaction], *, transaction_id: str
) -> Activity:
    def answered(stage: str, status: str | None) -> list[Transaction]:
        return [
            answer
            for answer in answers
            if answer.stage == stage and answer.status == status
        ]

    acceptances = answered(TRADE_ACCEPTED, None)
    mirrors = [answer for answer in answers if answer.stage == TRADE_ACCEPTED]
    accepted_at = (
        acceptances[0].proposed_at
        if acceptances
        else next((one.accepted_at for one in mirrors if one.accepted_at), None)
    )
    votes = tuple(
        VetoVote(team_id=answer.team_id, at=answer.proposed_at)
        for answer in answers
        if answer.stage == TRADE_VETO_VOTE
    )
    withdrawals = answered(TRADE_OFFER, CANCELED)
    final = (
        ("executed", answered(TRADE_ACCEPTED, EXECUTED)),
        # One vote is not a veto where the league needs several; the canceled
        # acceptance ESPN writes is what marks the trade ended.
        ("vetoed", answered(TRADE_ACCEPTED, CANCELED)),
        ("declined", [answer for answer in answers if answer.stage == TRADE_DECLINED]),
        # The mirror a decline writes is this same record, so it reads as a
        # withdrawal only where no decline stands beside it.
        (offer_ending(withdrawals[0]) if withdrawals else "withdrawn", withdrawals),
    )
    for outcome, deciding in final:
        if deciding:
            return Activity(
                transaction_id=transaction_id,
                kind="trade",
                record=offer,
                outcome=outcome,
                settled_at=max(happened_at(answer) for answer in deciding),
                accepted_at=accepted_at,
                veto_votes=votes,
            )
    # Anything else answers a trade waiting out its review: its acceptance, the
    # one record ESPN writes with no status, or a vote cast on it, whose own
    # EXECUTED says only that the vote was cast.
    if answers:
        return Activity(
            transaction_id=transaction_id,
            kind="trade",
            record=offer,
            outcome="accepted",
            due_at=(
                acceptances[-1].processed_at or offer.processed_at
                if acceptances
                else None
            ),
            accepted_at=accepted_at,
            veto_votes=votes,
        )
    return Activity(
        transaction_id=transaction_id, kind="trade", record=offer, outcome="pending"
    )


def _activity(
    root: Transaction, answers: Sequence[Transaction], *, transaction_id: str
) -> Activity:
    stage = root.stage
    if stage == WAIVER_CLAIM:
        return _claim(root, answers, transaction_id=transaction_id)
    if stage == TRADE_OFFER:
        return _trade(root, answers, transaction_id=transaction_id)
    kind = KINDS.get(stage, stage.lower())
    if kind == "lineup" and moves_a_player(root):
        kind = "add_drop"
    if stage in KINDS:
        return Activity(
            transaction_id=transaction_id,
            kind=kind,
            record=root,
            outcome="executed",
            settled_at=happened_at(root),
        )
    return _as_recorded(root, root, kind=kind, transaction_id=transaction_id)


def _unread_root(transaction_id: str, answers: Sequence[Transaction]) -> Activity:
    """A row built from what answered a transaction whose own record was not
    read. A mirror repeats its team and moves where a decline or a vote carries
    whoever cast it, so a mirror stands in where there is one."""
    mirrors = [
        answer
        for answer in answers
        if answer.stage in (WAIVER_CLAIM, TRADE_OFFER, TRADE_ACCEPTED)
        and answer.status is not None
    ]
    stand_in = (mirrors or list(answers))[0]
    if any(answer.stage == WAIVER_CLAIM for answer in answers):
        return _claim(stand_in, answers, transaction_id=transaction_id)
    if any(answer.stage.startswith("TRADE_") for answer in answers):
        return _trade(stand_in, answers, transaction_id=transaction_id)
    return _activity(stand_in, (), transaction_id=transaction_id)


def _feed_trades(feed: Iterable[ActivityTopic]) -> list[_FeedTrade]:
    trades: list[_FeedTrade] = []
    for topic in feed:
        messages = [
            message
            for message in topic.messages
            if message.event == ACCEPTED
            or message.event == TRADE_EXECUTED
            or message.event in VETOED
        ]
        if not messages or messages[0].event is None:
            continue
        at = messages[0].occurred_at or topic.occurred_at
        if at is None:
            continue
        trades.append(
            _FeedTrade(
                at=at,
                event=messages[0].event,
                items=tuple(
                    TransactionItem(
                        player_id=message.target_id,
                        action="TRADE",
                        from_team_id=message.from_team_id,
                        to_team_id=message.to_team_id,
                        from_lineup_slot_id=-1,
                        to_lineup_slot_id=-1,
                    )
                    for message in messages
                    if message.target_id is not None
                    and message.from_team_id is not None
                    and message.to_team_id is not None
                ),
            )
        )
    return sorted(trades, key=lambda trade: trade.at)


def _filled(activity: Activity, feed: Sequence[_FeedTrade]) -> Activity:
    """A trade this account was not party to, its players and its end taken from
    the feed. The acceptance is the one step both sources stamp."""
    accepted_at = activity.accepted_at
    if activity.kind != "trade" or activity.record.items or accepted_at is None:
        return activity
    acceptance = next(
        (
            trade
            for trade in feed
            if trade.event == ACCEPTED and abs(trade.at - accepted_at) <= _ONE_ACT
        ),
        None,
    )
    if acceptance is None:
        return activity
    filled = replace(activity, record=replace(activity.record, items=acceptance.items))
    if activity.outcome != "accepted":
        return filled
    # A player is in one accepted trade at a time, so what ends this one is the
    # next event moving exactly these players.
    ending = next(
        (
            trade
            for trade in feed
            if trade.at > acceptance.at
            and trade.players == acceptance.players
            and trade.event != ACCEPTED
        ),
        None,
    )
    if ending is None:
        return filled
    return replace(
        filled,
        outcome="executed" if ending.event == TRADE_EXECUTED else "vetoed",
        settled_at=ending.at,
        due_at=None,
    )


def activities(
    records: Iterable[Transaction], feed: Iterable[ActivityTopic] = ()
) -> list[Activity]:
    """One row per root record, with what answered it folded in."""
    ordered = sorted(records, key=lambda record: record.proposed_at)
    read = {record.transaction_id for record in ordered}
    answered = resolutions(ordered)
    rows = [
        _activity(
            record,
            answered.get(record.transaction_id, ()),
            transaction_id=record.transaction_id,
        )
        for record in ordered
        if record.related_transaction_id is None
    ]
    rows.extend(
        _unread_root(target, answers)
        for target, answers in answered.items()
        if target not in read
    )
    trades = _feed_trades(feed)
    return [_filled(row, trades) for row in rows]
