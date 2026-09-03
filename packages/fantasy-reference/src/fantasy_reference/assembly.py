"""The canonical state one outer turn is oriented from, and how it answered.

Assembly reads what the source integrations already hold and asks ESPN only
for a dataset it has none of, or one older than orientation can use. It calls
the same application operations the data MCPs call, and calls no MCP.
"""

import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum

from espn_fantasy import (
    League,
    LeagueSchedule,
    NflSeasonSchedule,
    PlayerRead,
    Roster,
    Team,
    Transaction,
    read_league,
    read_league_schedule,
    read_nfl_season_schedule,
    read_pending_transactions,
    read_players,
    read_roster,
    read_teams,
)
from espn_fantasy.transport import (
    EspnHttpClient,
    EspnTransportError,
    EspnUnreadableError,
)
from fantasy_state import CACHE_LIFETIME, Installation

SEASON_STRUCTURE = 21600.0
"""Seconds a season-long structure is oriented from before it is asked for
again. The NFL schedule is published once and amended by a postponement, which
is rare enough that meeting one hours late costs a lineup nothing."""

LEAGUE_RULES = 900.0
"""Seconds the league's own settings and standings are oriented from. A setting
moves when the owner moves it, and a standing when a matchup finishes."""

LIVE = 60.0
"""Seconds a roster, a projection, a score, or an outstanding claim is oriented
from. Short enough that a lineup set a minute ago is not reported as it was."""


class DatasetState(Enum):
    """What stood in for a dataset that did not answer."""

    STORED = "stored"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class SourceNote:
    """One dataset that did not answer from ESPN, and what it said instead."""

    dataset: str
    state: DatasetState
    detail: str


@dataclass(frozen=True)
class Snapshot:
    """One outer turn's view of the league.

    A dataset is nothing where it could not be read, and `notes` says why.
    """

    run_at: datetime
    installation: Installation | None
    league: League | None = None
    teams: tuple[Team, ...] | None = None
    nfl: NflSeasonSchedule | None = None
    roster: Roster | None = None
    figures: PlayerRead | None = None
    schedule: LeagueSchedule | None = None
    pending: tuple[Transaction, ...] | None = None
    notes: tuple[SourceNote, ...] = ()


async def _dataset[T](
    notes: list[SourceNote],
    dataset: str,
    read: Callable[[float], Awaitable[T]],
    max_age: float,
) -> T | None:
    """One dataset at the age orientation wants it, or the last one stored.

    A refusal does not blank the turn: what was retrieved earlier still orients
    better than nothing, and the note beside it is what stops it reading as
    current.
    """
    try:
        return await read(max_age)
    except EspnUnreadableError as unusable:
        # The body ESPN sent is what was stored, so reading it again parses the
        # same bytes into the same failure.
        notes.append(SourceNote(dataset, DatasetState.UNAVAILABLE, str(unusable)))
        return None
    except (EspnTransportError, OSError, sqlite3.Error) as refused:
        detail = str(refused)
    try:
        stored = await read(CACHE_LIFETIME)
    except (EspnTransportError, OSError, sqlite3.Error):
        notes.append(SourceNote(dataset, DatasetState.UNAVAILABLE, detail))
        return None
    notes.append(SourceNote(dataset, DatasetState.STORED, detail))
    return stored


def _named_players(
    roster: Roster | None, pending: Sequence[Transaction] | None
) -> tuple[int, ...]:
    """Every player this turn will name, so one read carries all their figures."""
    wanted = {entry.player.player_id for entry in roster.entries} if roster else set()
    for transaction in pending or ():
        wanted.update(item.player_id for item in transaction.items)
    return tuple(sorted(wanted))


async def assemble(http: EspnHttpClient, installation: Installation) -> Snapshot:
    """Read the league as it stands, without letting one refusal cost the rest."""
    notes: list[SourceNote] = []
    where = {"season": installation.season, "league_id": installation.league_id}

    league = await _dataset(
        notes,
        "league settings",
        lambda age: read_league(http, **where, max_age=age),
        LEAGUE_RULES,
    )
    nfl = await _dataset(
        notes,
        "NFL schedule",
        lambda age: read_nfl_season_schedule(
            http, season=installation.season, max_age=age
        ),
        SEASON_STRUCTURE,
    )
    teams = await _dataset(
        notes,
        "standings",
        lambda age: read_teams(http, **where, max_age=age),
        LEAGUE_RULES,
    )
    roster = await _dataset(
        notes,
        "roster",
        lambda age: read_roster(
            http, **where, team_id=installation.team_id, max_age=age
        ),
        LIVE,
    )
    schedule = await _dataset(
        notes,
        "fantasy schedule",
        lambda age: read_league_schedule(http, **where, max_age=age),
        LIVE,
    )
    pending = await _dataset(
        notes,
        "outstanding transactions",
        lambda age: read_pending_transactions(http, **where, max_age=age),
        LIVE,
    )

    figures = None
    player_ids = _named_players(roster, pending)
    if league is not None and player_ids:
        scoring_period = league.current_scoring_period
        figures = await _dataset(
            notes,
            "player figures",
            lambda age: read_players(
                http,
                season=installation.season,
                league_id=installation.league_id,
                scoring_period=scoring_period,
                player_ids=player_ids,
                max_age=age,
            ),
            LIVE,
        )

    return Snapshot(
        run_at=datetime.now(UTC),
        installation=installation,
        league=league,
        teams=teams,
        nfl=nfl,
        roster=roster,
        figures=figures,
        schedule=schedule,
        pending=pending,
        notes=tuple(notes),
    )
