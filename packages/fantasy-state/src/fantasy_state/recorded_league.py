"""The bound league rebuilt from what the recorder kept, as it stood at any
attempt."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from espn_fantasy import (
    League,
    Team,
    Transaction,
    recorded_league,
    recorded_teams,
    recorded_transactions,
)
from espn_fantasy.league_activity import (
    UNSETTLED,
    VETOED_ANSWER,
    Review,
    arrived_by_trade,
    deciding_votes,
    execution,
    moved_together,
    tallied,
)
from espn_fantasy.transactions import TRADE_ACCEPTED, TRADE_VETO_VOTE

from .history import LEAGUE, Attempt, KeptRecord, SqliteHistory

_ONE_ACT = timedelta(seconds=2)
"""How far apart ESPN can stamp two records of one act."""


@dataclass(frozen=True, slots=True)
class RecordedLeague:
    league: League
    read: Attempt
    """The league read in force at the attempt asked about."""


def league_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> RecordedLeague | None:
    """The league's settings and status as they stood at attempt `at`, and
    nothing where the recorder had not read this league that season by then."""
    read = history.last_kept(source=LEAGUE, at=at)
    if read is None or (read.scope or {}).get("league_id") != league_id:
        return None
    where = {"season": season, "league_id": league_id}
    settings = history.league_state(**where, kind="settings", at=at).get(0)
    if settings is None:
        return None
    league = recorded_league(
        **where,
        scoring_period=(read.scope or {})["scoring_period"],
        settings=settings,
        status=history.league_state(**where, kind="status", at=at)[0],
    )
    return RecordedLeague(league, read)


def teams_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> tuple[Team, ...]:
    """Every team of the league as it stood at attempt `at`: its record with
    ESPN's playoff outlook, and its managers' names."""
    where = {"season": season, "league_id": league_id}
    return recorded_teams(
        history.league_state(**where, kind="team", at=at),
        history.league_state(**where, kind="managers", at=at),
    )


def _kept_transactions(
    history: SqliteHistory, *, season: int, league_id: int, kind: str, at: int
) -> tuple[Transaction, ...]:
    return recorded_transactions(
        history.league_state(
            season=season, league_id=league_id, kind=kind, at=at
        ).values()
    )


def pending_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> tuple[Transaction, ...]:
    """What was pending for the bound team as it stood at attempt `at`: its own
    claims and offers, and the offers made to it."""
    return _kept_transactions(
        history, season=season, league_id=league_id, kind="pending", at=at
    )


def transactions_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> tuple[Transaction, ...]:
    """Every transaction of the season kept by attempt `at`, oldest first."""
    return _kept_transactions(
        history, season=season, league_id=league_id, kind="transaction", at=at
    )


def reviews_at(
    history: SqliteHistory,
    *,
    season: int,
    league_id: int,
    at: int,
    records: Iterable[Transaction],
) -> dict[str, Review]:
    """Each trade among `records` that the bound team's records answer without
    naming, by its id, as the history shows it by attempt `at`: its players,
    and how it ended once it left review."""
    read = {record.transaction_id for record in records}
    answers: dict[str, list[Transaction]] = {}
    for record in records:
        target = record.related_transaction_id
        if (
            target is not None
            and target not in read
            and not record.items
            and record.stage in (TRADE_ACCEPTED, TRADE_VETO_VOTE)
        ):
            answers.setdefault(target, []).append(record)
    where = {"season": season, "league_id": league_id}

    def rosters(attempt: int) -> dict[Any, Any]:
        return history.league_state(**where, kind="roster", at=attempt)

    reviews: dict[str, Review] = {}
    for target, answered in answers.items():
        kept = history.league_state_kept(
            **where, kind="pending", record_id=target, at=at
        )
        review = (
            _unreviewed(history, where, at, answered, rosters)
            if kept is None
            else _reviewed(history, where, kept, answered, rosters)
        )
        if review is not None:
            reviews[target] = review
    return reviews


def _reviewed(
    history: SqliteHistory,
    where: Mapping[str, int],
    kept: KeptRecord,
    answers: Sequence[Transaction],
    rosters: Callable[[int], dict[Any, Any]],
) -> Review | None:
    """A trade the history kept while it waited out its review. Once it left,
    the rosters say whether it executed, and its votes whether it was
    vetoed."""
    trades = [
        record
        for record in recorded_transactions([kept.record])
        if record.stage == TRADE_ACCEPTED
    ]
    if not trades:
        return None
    (trade,) = trades
    if kept.removed is None:
        return Review(trade.items, "accepted")
    # From the read that first kept it rather than the one before it left: a
    # read asks for the rosters after what is pending, so a trade executing
    # between the two shows its players moved a read before it shows it gone.
    executed = execution(
        trade, arrived_by_trade(rosters(kept.first_kept), rosters(kept.removed))
    )
    if executed is not None:
        return Review(trade.items, "executed", executed.at)
    settings = history.league_state(**where, kind="settings", at=kept.removed).get(0)
    required = (settings or {}).get("tradeSettings", {}).get("vetoVotesRequired")
    votes = [vote for vote in answers if vote.stage == TRADE_VETO_VOTE]
    # The trade as kept carries each team's answer as the last read to see it
    # pending found it, so only a vote cast since is counted on top.
    seen = history.last_kept(source=LEAGUE, at=kept.removed - 1)
    since = [
        vote
        for vote in votes
        if seen is None or vote.proposed_at.timestamp() > seen.finished_at
    ]
    deciding = deciding_votes(
        tallied(since, {trade.transaction_id: trade}), required
    ).get(trade.transaction_id)
    if deciding is not None:
        return Review(trade.items, "vetoed", deciding.proposed_at)
    vetoing = [
        team for team, answer in trade.team_responses.items() if answer == VETOED_ANSWER
    ]
    if required and len(vetoing) >= required:
        return Review(
            trade.items,
            "vetoed",
            max((vote.proposed_at for vote in votes), default=None),
        )
    return Review(trade.items, UNSETTLED)


def _unreviewed(
    history: SqliteHistory,
    where: Mapping[str, int],
    at: int,
    answers: Sequence[Transaction],
    rosters: Callable[[int], dict[Any, Any]],
) -> Review | None:
    """A trade the history never kept under review, as in a league with none:
    the players who arrived by trade in the read that first kept its
    acceptance, where those of one trade alone did and the accepting team is
    among them."""
    accepted = next((one for one in answers if one.stage == TRADE_ACCEPTED), None)
    # A trade that drew a vote was under review, however briefly.
    if accepted is None or any(one.stage == TRADE_VETO_VOTE for one in answers):
        return None
    seen = history.league_state_kept(
        **where, kind="transaction", record_id=accepted.transaction_id, at=at
    )
    before = {} if seen is None else rosters(seen.first_kept - 1)
    # With no earlier reading of the rosters, every player held by trade
    # would read as having just arrived.
    if seen is None or not before:
        return None
    together = moved_together(
        arrived_by_trade(before, rosters(seen.first_kept)), before
    )
    if len(together) != 1:
        return None
    (trade,) = together
    teams = {
        team for item in trade.items for team in (item.from_team_id, item.to_team_id)
    }
    if accepted.team_id not in teams or (
        trade.at is not None and trade.at < accepted.proposed_at - _ONE_ACT
    ):
        return None
    return Review(trade.items, "executed", trade.at)
