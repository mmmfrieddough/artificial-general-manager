"""Reading a source and keeping the read in the history as one attempt."""

import json
import sqlite3
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from espn_fantasy import (
    ProjectionLine,
    read_nfl_schedule_records,
    read_season_state,
    read_template_projections,
)
from espn_fantasy.league_state import (
    read_league_state,
    read_matchup_scores,
    read_moves,
    read_roster_entries,
    read_waiver_pool,
)
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnStatusError,
    EspnTransportError,
    EspnUnreadableError,
)

from .history import (
    NFL_CLUB,
    NFL_GAME,
    NFL_SCHEDULE,
    REFUSED,
    REST_OF_SEASON,
    ROSTERS,
    SEASON,
    WAIVERS,
    WEEK,
    Fact,
    Listing,
    Split,
    SqliteHistory,
)
from .installation import Installation


@dataclass(frozen=True, slots=True)
class Reading:
    season: int
    scope: Mapping[str, Any]
    entries: int
    facts: tuple[Fact, ...]
    failed: Mapping[str, Exception] = field(default_factory=dict)
    """Each part of the source that could not be read. The attempt is kept as
    failed, with what the other parts gave."""

    listed: tuple[Listing, ...] = ()


def spelled(value: Any) -> str | None:
    """One spelling per value, so an unchanged one compares equal with what was
    kept before."""
    if value is None:
        return None
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def failure_kind(failure: Exception) -> str:
    """How an ESPN read failed, as its attempt keeps it."""
    if isinstance(failure, EspnStatusError) and failure.status_code == 401:
        return REFUSED
    if isinstance(failure, EspnUnreadableError):
        return "unreadable"
    if isinstance(failure, EspnTransportError):
        return "transport"
    return "error"


def keep(
    history: SqliteHistory,
    *,
    source: str,
    started_at: float,
    reading: Reading,
    failure: Callable[[Exception], str] = failure_kind,
) -> int:
    """Keep one read of a source as an attempt, returning how many facts
    changed."""
    kinds = {part: failure(error) for part, error in reading.failed.items()}
    return history.record_attempt(
        source=source,
        started_at=started_at,
        finished_at=time.time(),
        outcome="failed" if kinds else "read",
        failure=next(iter(kinds.values()), None),
        season=reading.season,
        scope={**reading.scope, "failed": kinds} if kinds else reading.scope,
        entries=reading.entries,
        facts=reading.facts,
        listed=reading.listed,
    )


def league_facts(
    season: int, league_id: int, kind: str, records: Mapping[Any, Any]
) -> tuple[Fact, ...]:
    return tuple(
        Fact("league_state", (season, league_id, kind, key), (spelled(record),))
        for key, record in records.items()
    )


def _whole(season: int, league_id: int, kind: str, facts: Iterable[Fact]) -> Listing:
    return Listing(
        "league_state",
        (season, league_id, kind),
        frozenset(fact.key for fact in facts),
    )


_PARTS = (EspnTransportError, sqlite3.Error)
"""What one part of the league read can fail with while the rest is still kept,
an error from the file of the read cache it goes through among them."""


async def read_bound_league(
    http: EspnHttpClient, installation: Installation
) -> Reading:
    """The bound league: its settings, status, teams and their managers' names,
    transactions, and pending items; the closed period's moves, and the coming
    one's while ESPN files moves there; every roster and which of its players are
    locked; and the players on waivers."""
    season, league_id = installation.season, installation.league_id
    where = {"season": season, "league_id": league_id}
    state = await read_league_state(http, **where)
    period = state.scoring_period
    failed: dict[str, Exception] = {}
    moves = dict(state.moves)
    # A move filed just before the period turned over is in the one that
    # closed, and one filed before the next period opens is in that one.
    others = [period - 1] if period > state.status.get("firstScoringPeriod", 1) else []
    if (coming := state.status.get("transactionScoringPeriod", period)) > period:
        others.append(coming)
    for other in others:
        try:
            moves |= await read_moves(http, **where, scoring_period=other)
        except _PARTS as failure:
            failed[f"moves of period {other}"] = failure

    pending = league_facts(season, league_id, "pending", state.pending)
    facts = [
        *league_facts(season, league_id, "settings", {0: state.settings}),
        *league_facts(season, league_id, "status", {0: state.status}),
        *league_facts(season, league_id, "team", state.teams),
        *league_facts(season, league_id, "managers", state.managers),
        *league_facts(season, league_id, "transaction", moves),
        *pending,
    ]
    listed = [_whole(season, league_id, "pending", pending)]
    try:
        rosters = await read_roster_entries(http, **where)
    except _PARTS as failure:
        failed[ROSTERS] = failure
    else:
        facts += league_facts(season, league_id, "roster", rosters.entries)
        facts += league_facts(season, league_id, "locks", rosters.locks)
    try:
        waivers = await read_waiver_pool(http, **where, scoring_period=period)
    except _PARTS as failure:
        failed[WAIVERS] = failure
    else:
        waiting = league_facts(season, league_id, "waiver", waivers)
        facts += waiting
        listed.append(_whole(season, league_id, "waiver", waiting))
    return Reading(
        season=season,
        scope={"league_id": league_id, "scoring_period": period},
        entries=len(facts),
        facts=tuple(facts),
        failed=failed,
        listed=tuple(listed),
    )


async def read_bound_matchups(
    http: EspnHttpClient, installation: Installation
) -> Reading:
    """Every matchup of the bound league's season, with its score and result."""
    season, league_id = installation.season, installation.league_id
    scores = await read_matchup_scores(http, season=season, league_id=league_id)
    facts = league_facts(season, league_id, "matchup", scores.matchups)
    return Reading(
        season=season,
        scope={"league_id": league_id, "matchup_period": scores.matchup_period},
        entries=len(facts),
        facts=facts,
        listed=(_whole(season, league_id, "matchup", facts),),
    )


async def read_template(public: EspnHttpClient, anonymous: EspnHttpClient) -> Reading:
    """Every player's projections and results alongside the NFL schedule."""
    state = await read_season_state(public)
    season = state.season
    template = await read_template_projections(
        anonymous, season=season, scoring_period=state.scoring_period
    )
    splits: dict[tuple[Split, int | None], Mapping[int, ProjectionLine]] = {
        **{(WEEK, week): lines for week, lines in template.weeks.items()},
        (SEASON, None): template.season,
        (REST_OF_SEASON, None): template.rest_of_season,
    }
    failed: dict[str, Exception] = {}
    clubs: tuple[Fact, ...] = ()
    listed: tuple[Listing, ...] = ()
    try:
        schedule = await read_nfl_schedule_records(public, season=season)
    except _PARTS as failure:
        failed[NFL_SCHEDULE] = failure
    else:
        clubs = tuple(
            Fact("pro_teams", (season, team_id), (team["abbrev"],))
            for team_id, team in schedule.teams.items()
        )
        for kind, records in ((NFL_CLUB, schedule.teams), (NFL_GAME, schedule.games)):
            facts = tuple(
                Fact("nfl_schedule", (season, kind, key), (spelled(record),))
                for key, record in records.items()
            )
            clubs += facts
            listed += (
                Listing(
                    "nfl_schedule",
                    (season, kind),
                    frozenset(fact.key for fact in facts),
                ),
            )
    return Reading(
        season=season,
        scope={"scoring_period": state.scoring_period},
        entries=len(template.players),
        failed=failed,
        listed=listed,
        facts=(
            *clubs,
            *(
                Fact(
                    "projections",
                    (season, player_id, split, week),
                    (spelled(stats),),
                )
                for (split, week), lines in splits.items()
                for player_id, stats in lines.items()
            ),
            *(
                Fact("results", (season, *played), (spelled(stats),))
                for played, stats in template.results.items()
            ),
            *(
                Fact(
                    "players",
                    (season, player_id),
                    (
                        player.name,
                        player.pro_team_id,
                        player.position_id,
                        spelled(player.eligible_slots),
                        player.injury_status,
                        player.last_news_at,
                        player.droppable,
                    ),
                )
                for player_id, player in template.players.items()
            ),
            *(
                Fact("ownership", (season, player_id), (spelled(player.ownership),))
                for player_id, player in template.players.items()
            ),
        ),
    )
