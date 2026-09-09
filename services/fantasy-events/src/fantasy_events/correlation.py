"""One real move seen through four views, reported once.

ESPN describes the same roster move in several places at once and no two of
them share an identifier: the transaction views carry a UUID the activity feed
never mentions, and a roster snapshot carries only what differs between two
reads. So the views are matched on the move itself, and on one end of it: the
feed names the team a player joined and leaves free agency and the counterparty
unsaid, so a key holding both ends would match nothing across views.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto

from espn_fantasy import EXECUTED, ActivityTopic, Transaction, resolutions
from espn_fantasy.transactions import TRADE_ACCEPTED, TRADE_OFFER, WAIVER_CLAIM

from .cadence import POLL_INTERVALS, MonitoredSource

FREE_AGENCY = 0
"""What ESPN puts where a team id goes when the player is on no team. League
team ids start at one, so this never collides with a real side."""

PENDING = "PENDING"
"""The status of a record still waiting on the run or the answer that resolves
it."""

LEAGUE_PROCESSED = "PROCESS"
"""The execution type ESPN's own nightly job writes, and the only mark it
leaves on a record it acted on."""

WITHDRAWN = "CANCEL"
"""The execution type on an offer its proposer pulled back and on a claim its
filer cancelled. The status such a record carries is not relied on."""

MOVING_STAGES = frozenset({"FREEAGENT", WAIVER_CLAIM, TRADE_OFFER, TRADE_ACCEPTED})
"""The record stages that carry a player between teams. A decline, a veto and
an uphold are absent because each repeats the offer's own items while refusing
it."""

SOURCE_PRECEDENCE: Mapping[MonitoredSource, int] = {
    MonitoredSource.LEAGUE_SNAPSHOT: 1,
    MonitoredSource.RECENT_ACTIVITY: 2,
    MonitoredSource.PENDING_TRANSACTIONS: 3,
    MonitoredSource.TRANSACTIONS: 4,
}
"""How much each view says about a move it carries. The NFL.com pages are
absent, carrying availability rather than a player changing hands.

A transaction record carries the filing member, the bid and the timestamps. The
activity feed carries the acting member and little else. A snapshot diff
carries only that a player changed hands, and carries it late.
"""


class MoveSide(Enum):
    """Which end of a move a view stated."""

    JOINED = auto()
    LEFT = auto()


class MoveStage(Enum):
    """Whether a move has happened or has only been filed.

    Filing a claim and the nightly job granting it are two separate changes
    and must not collapse into one.
    """

    PROPOSED = auto()
    EXECUTED = auto()


@dataclass(frozen=True, slots=True)
class Move:
    """One player and the team he joined or left."""

    player_id: int
    team_id: int
    side: MoveSide
    stage: MoveStage


@dataclass(frozen=True, slots=True)
class Observation:
    move: Move
    source: MonitoredSource
    at: datetime
    """When the view says the move happened, or when a snapshot diff saw it."""

    record_id: str | None
    """The view's own identifier for what was read. A snapshot diff has none."""


CORRELATION_WINDOW = 3 * POLL_INTERVALS[MonitoredSource.LEAGUE_SNAPSHOT]
"""How far after the first view of a move a later view may still be the same
move.

A snapshot diff is stamped when it was read rather than when it happened, and
it can be two intervals behind: one waiting for the poll that notices, and one
more because that poll may be answered from a cached document as old as the
interval itself. Two intervals is the floor and the third is margin.
"""


def correlate(observations: Iterable[Observation]) -> tuple[Observation, ...]:
    """One observation per move, from the view that says most about it."""
    seen_by_move: dict[Move, list[Observation]] = {}
    for observation in observations:
        seen_by_move.setdefault(observation.move, []).append(observation)

    kept: list[Observation] = []
    for seen in seen_by_move.values():
        seen.sort(key=lambda observation: observation.at)
        cluster: list[Observation] = [seen[0]]
        for observation in seen[1:]:
            if observation.at - cluster[0].at > CORRELATION_WINDOW:
                kept.append(_richest(cluster))
                cluster = []
            cluster.append(observation)
        kept.append(_richest(cluster))
    return tuple(
        sorted(kept, key=lambda observation: (observation.at, _rank(observation)))
    )


def _rank(observation: Observation) -> int:
    return SOURCE_PRECEDENCE[observation.source]


def _richest(cluster: Sequence[Observation]) -> Observation:
    """The fullest account of a move, and the earliest where two views tie."""
    return min(cluster, key=lambda observation: (-_rank(observation), observation.at))


def transaction_moves(
    records: Sequence[Transaction], *, source: MonitoredSource
) -> tuple[Observation, ...]:
    """What a transaction view says moved, less what has already been answered.

    Resolving a record never rewrites it, so a declined offer keeps reading as
    pending and the cancelled mirror of it keeps the offer's own items. What
    answers a record is any other record naming it, which is also how a granted
    claim retires the claim it granted.
    """
    answered = resolutions(records)
    observations: list[Observation] = []
    for record in records:
        stage = _stage(record)
        if stage is None or record.transaction_id in answered:
            continue
        at = _happened_at(record, stage)
        for item in record.items:
            sides = (
                (item.to_team_id, MoveSide.JOINED),
                (item.from_team_id, MoveSide.LEFT),
            )
            observations += [
                Observation(
                    move=Move(
                        player_id=item.player_id,
                        team_id=team_id,
                        side=side,
                        stage=stage,
                    ),
                    source=source,
                    at=at,
                    record_id=record.transaction_id,
                )
                for team_id, side in sides
                if team_id != FREE_AGENCY
            ]
    return tuple(observations)


def _stage(record: Transaction) -> MoveStage | None:
    """An acceptance is the one type carrying no status key, and ESPN's own job
    marks the record it executed by execution type rather than by advancing a
    status.
    """
    if record.stage not in MOVING_STAGES or record.execution_type == WITHDRAWN:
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


def _happened_at(record: Transaction, stage: MoveStage) -> datetime:
    """When the move the record describes took place.

    On anything still outstanding the processing date is a published deadline
    rather than an event, so reading it there stamps the move in the future.
    """
    if stage is MoveStage.EXECUTED and record.processed_at is not None:
        return record.processed_at
    return record.proposed_at


ACTIVITY_STAGES: Mapping[str, MoveStage] = {
    "TRANSACTION_FREEAGENT_ADD": MoveStage.EXECUTED,
    "TRANSACTION_FREEAGENT_DROP": MoveStage.EXECUTED,
    "TRANSACTION_WAIVER_ADD": MoveStage.EXECUTED,
    "TRANSACTION_WAIVER_DROP": MoveStage.EXECUTED,
    "TRANSACTION_TRADE_PROCESSED": MoveStage.EXECUTED,
    "TRANSACTION_TRADE_PROPOSAL": MoveStage.PROPOSED,
    "TRANSACTION_TRADE_PROPOSAL_TRADE": MoveStage.PROPOSED,
}
"""The feed events that move a player, under the names the library decodes
them to. The events answering a move rather than making one are absent."""


def activity_moves(topics: Sequence[ActivityTopic]) -> tuple[Observation, ...]:
    """What the league feed says moved.

    The feed carries executed transactions and trade offers only. A waiver
    claim waiting to process writes nothing here for anyone, including the team
    that filed it, so a claim reaches this view no earlier than the moment it
    is granted.
    """
    observations: list[Observation] = []
    for topic in topics:
        for message in topic.messages:
            stage = ACTIVITY_STAGES.get(message.event or "")
            at = message.occurred_at or topic.occurred_at
            if stage is None or at is None or message.target_id is None:
                continue
            sides = (
                (message.to_team_id, MoveSide.JOINED),
                (message.from_team_id, MoveSide.LEFT),
            )
            observations += [
                Observation(
                    move=Move(
                        player_id=message.target_id,
                        team_id=team_id,
                        side=side,
                        stage=stage,
                    ),
                    source=MonitoredSource.RECENT_ACTIVITY,
                    at=at,
                    record_id=message.message_id,
                )
                for team_id, side in sides
                if team_id is not None and team_id != FREE_AGENCY
            ]
    return tuple(observations)
