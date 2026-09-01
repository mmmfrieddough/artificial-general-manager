"""What each poll writes down, for questions whose window is the season itself.

Nothing reads these rows back yet. They exist because the comparisons they feed
are between two moments, and the earlier moment cannot be revisited once it has
passed.
"""

import json
from dataclasses import asdict
from typing import Any

from espn_fantasy import (
    League,
    StatLine,
    Team,
    read_pending_transactions,
    read_players,
    read_teams,
    read_transactions,
)
from espn_fantasy.transport import EspnHttpClient
from fantasy_state import SqliteObservations

FRESH = 0.0
"""What every read here asks for, so an observation's time is the moment ESPN
last stood behind the value rather than the moment a cached copy was read."""

PROJECTION_LOOKBACK = 3
"""Weeks behind the current one that keep being read. Whether a week's stored
projection survives that week being played is the question, so the week has to
be asked for again after it is over."""

WAIVER_STATUS = "espn.waiver_status"
WAIVER_ORDER = "espn.waiver_order"
PENDING_TRANSACTIONS = "espn.pending_transactions"
PENDING_TRANSACTION = "espn.pending_transaction"
TRANSACTION = "espn.transaction"
WEEKLY_PROJECTION = "espn.weekly_projection"
SEASON_PROJECTION = "espn.season_projection"


async def record_waiver_state(
    http: EspnHttpClient, observations: SqliteObservations, league: League
) -> int:
    """Record where waiver processing stands, and report how much of it moved.

    The pending set is recorded whole rather than one row per claim: a claim
    leaving the set is what a processing run looks like from outside, and an
    absence records nothing on its own.
    """
    where = f"{league.season}/{league.league_id}"
    teams = await read_teams(
        http, season=league.season, league_id=league.league_id, max_age=FRESH
    )
    pending = await read_pending_transactions(
        http, season=league.season, league_id=league.league_id, max_age=FRESH
    )
    history = await read_transactions(
        http, season=league.season, league_id=league.league_id, max_age=FRESH
    )

    recorded = [
        observations.record(
            kind=WAIVER_STATUS, subject=where, value=_waiver_status(league)
        ),
        observations.record(
            kind=WAIVER_ORDER, subject=where, value=_waiver_order(teams)
        ),
        observations.record(
            kind=PENDING_TRANSACTIONS,
            subject=where,
            value=_value(sorted(record.transaction_id for record in pending)),
        ),
        # One id reports a different stage in each view, so a single subject
        # holding both would read as a transition on every poll.
        *(
            observations.record(
                kind=kind, subject=record.transaction_id, value=_value(asdict(record))
            )
            for kind, records in (
                (PENDING_TRANSACTION, pending),
                (TRANSACTION, history),
            )
            for record in records
        ),
    ]
    return sum(recorded)


async def record_projections(
    http: EspnHttpClient, observations: SqliteObservations, league: League
) -> int:
    """Record what ESPN currently projects for the weeks still worth asking about.

    The players are whoever is most widely owned when the read is made, so a
    player who falls out of that set stops being read and contributes no pair.
    Which players they are does not matter to the comparison, only that enough
    of them stay in the set across the weeks either side of one being played.
    """
    # ESPN reports a period the league's own season has not reached yet while
    # already publishing a projection for its first week.
    current = max(league.current_scoring_period, league.first_scoring_period)
    recorded = 0
    for week in range(
        max(league.first_scoring_period, current - PROJECTION_LOOKBACK), current + 1
    ):
        read = await read_players(
            http,
            season=league.season,
            league_id=league.league_id,
            scoring_period=week,
            max_age=FRESH,
        )
        for player in read.players:
            recorded += observations.record(
                kind=WEEKLY_PROJECTION,
                subject=f"{league.season}/{league.league_id}/{week}/{player.player_id}",
                value=_projection(
                    player.pregame_projection(season=league.season, scoring_period=week)
                ),
            )
            if week == current:
                # The same figure whichever week's read carried it back.
                recorded += observations.record(
                    kind=SEASON_PROJECTION,
                    subject=f"{league.season}/{league.league_id}/{player.player_id}",
                    value=_projection(player.season_projection(season=league.season)),
                )
    return recorded


def _waiver_status(league: League) -> str:
    status = league.waiver_status
    return _value(
        {
            "current_scoring_period": league.current_scoring_period,
            "last_execution": status.last_execution,
            "order_edited": status.order_edited,
            "runs": {str(run): count for run, count in status.runs.items()},
            "transaction_scoring_period": status.transaction_scoring_period,
        }
    )


def _waiver_order(teams: tuple[Team, ...]) -> str:
    return _value({str(team.team_id): team.waiver_rank for team in teams})


def _projection(line: StatLine | None) -> str:
    if line is None:
        return _value(None)
    # A total with nothing behind it is unknown rather than zero, so the
    # component count travels with the figure it qualifies.
    return _value({"components": line.component_count, "points": line.points})


def _value(payload: Any) -> str:
    """One value's stable text, so that an unchanged reading compares equal."""
    return json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
