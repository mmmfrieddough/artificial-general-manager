"""The bound league rebuilt from what the recorder kept, as it stood at any
attempt."""

from dataclasses import dataclass
from typing import Any

from espn_fantasy import (
    ActivityTopic,
    League,
    LeagueSchedule,
    Team,
    Transaction,
    recorded_league,
    recorded_schedule,
    recorded_teams,
    recorded_transactions,
)
from espn_fantasy.activity import recorded_activity

from .history import LEAGUE, MATCHUPS, Attempt, SqliteHistory


@dataclass(frozen=True, slots=True)
class RecordedLeague:
    league: League
    read: Attempt
    """The league read in force at the attempt asked about."""


def latest_read(
    history: SqliteHistory,
    *,
    source: str,
    season: int,
    league_id: int,
    at: int,
    part: str | None = None,
) -> Attempt | None:
    """The read of this league's season by `source` in force at attempt `at`,
    or the one its `part` was last read in, and nothing where there was none by
    then."""
    read = history.last_kept(source=source, season=season, at=at, part=part)
    if read is None or (read.scope or {}).get("league_id") != league_id:
        return None
    return read


def league_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> RecordedLeague | None:
    """The league's settings and status as they stood at attempt `at`, and
    nothing where the recorder had not read this league that season by then."""
    read = latest_read(
        history, source=LEAGUE, season=season, league_id=league_id, at=at
    )
    if read is None:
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


def schedule_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> LeagueSchedule | None:
    """Every matchup of the season as it stood at attempt `at`, with the scores
    and ESPN's live projections of the period in progress, and nothing where the
    recorder had not read the matchups by then."""
    where: dict[str, Any] = {"season": season, "league_id": league_id, "at": at}
    read = latest_read(history, source=MATCHUPS, **where)
    if read is None:
        return None
    # The period as of the matchups' own read: a league read already in the next
    # one would settle a matchup on a score from before it ended.
    period = (read.scope or {}).get("matchup_period")
    if period is None:
        # Older attempts in the history carry no matchup period.
        period = history.league_state(**where, kind="status")[0]["currentMatchupPeriod"]
    matchups = history.league_state(**where, kind="matchup")
    return recorded_schedule(
        [matchups[key] for key in sorted(matchups)],
        matchup_period=period,
        settings=history.league_state(**where, kind="settings")[0],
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
) -> tuple[ActivityTopic, ...]:
    """Every topic of the season's activity feed kept by attempt `at`, in no
    order."""
    return recorded_activity(
        history.league_state(
            season=season, league_id=league_id, kind="activity", at=at
        ).values()
    )
