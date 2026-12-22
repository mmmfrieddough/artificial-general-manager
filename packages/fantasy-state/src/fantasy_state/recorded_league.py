"""The bound league rebuilt from what the recorder kept, as it stood at any
attempt."""

from dataclasses import dataclass

from espn_fantasy import (
    ActivityTopic,
    League,
    Team,
    Transaction,
    recorded_league,
    recorded_teams,
    recorded_transactions,
)
from espn_fantasy.activity import parse_activity

from .history import ACTIVITY, LEAGUE, Attempt, SqliteHistory


@dataclass(frozen=True, slots=True)
class RecordedLeague:
    league: League
    read: Attempt
    """The league read in force at the attempt asked about."""


@dataclass(frozen=True, slots=True)
class RecordedActivity:
    topics: tuple[ActivityTopic, ...]
    """Newest first, as ESPN gives them."""

    read: Attempt
    """The feed read in force at the attempt asked about."""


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


def activity_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> RecordedActivity | None:
    """The league's activity feed as it stood at attempt `at`, and nothing
    where the recorder had not read this league's by then."""
    read = history.last_kept(source=ACTIVITY, at=at)
    if read is None or (read.scope or {}).get("league_id") != league_id:
        return None
    topics = history.league_state(
        season=season, league_id=league_id, kind="activity", at=at
    )
    return RecordedActivity(
        parse_activity(
            {"topics": sorted(topics.values(), key=lambda one: -one["date"])}
        ),
        read,
    )
