"""Semantic reads, and the ESPN addresses and views behind them."""

import json
from collections.abc import Callable, Sequence
from typing import Any

from .matchups import LeagueSchedule, parse_league_schedule
from .nfl_games import NflSeasonSchedule, parse_nfl_season_schedule
from .players import Player, parse_players, player_stat_filter
from .transport import EspnHttpClient, EspnUnavailableError

READS_BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
LEAGUE_SCHEDULE = "league_schedule"
NFL_SCHEDULE = "nfl_schedule"
PLAYERS = "players"

DEFAULT_RECENT_RESULTS = 4
"""Recent enough to show a trend without reaching back past a role change."""

DEFAULT_POOL_LIMIT = 50
"""A filter carrying no bound returns the entire pool, several megabytes of it."""


def _league_url(season: int, league_id: int) -> str:
    return f"{READS_BASE}/seasons/{season}/segments/0/leagues/{league_id}"


def _parsed[T](operation: str, payload: Any, parse: Callable[[Any], T]) -> T:
    """Every read fails the same way, so callers only ever see a transport error."""
    try:
        return parse(payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise EspnUnavailableError(operation, f"unusable body: {exc}") from exc


async def read_league_schedule(
    http: EspnHttpClient, *, season: int, league_id: int
) -> LeagueSchedule:
    """Every matchup of the season, with the period in progress scored."""
    payload = await http.get_json(
        operation=LEAGUE_SCHEDULE,
        url=_league_url(season, league_id),
        params={"view": ["mMatchupScore", "mSettings"]},
    )
    return _parsed(LEAGUE_SCHEDULE, payload, parse_league_schedule)


async def read_nfl_season_schedule(
    http: EspnHttpClient, *, season: int
) -> NflSeasonSchedule:
    """Kickoffs, byes, and lock eligibility for the whole NFL season."""
    payload = await http.get_json(
        operation=NFL_SCHEDULE,
        url=f"{READS_BASE}/seasons/{season}",
        params={"view": "proTeamSchedules_wl"},
    )
    return _parsed(NFL_SCHEDULE, payload, parse_nfl_season_schedule)


async def read_players(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    scoring_period: int,
    player_ids: Sequence[int] | None = None,
    pool_statuses: Sequence[str] | None = None,
    limit: int | None = DEFAULT_POOL_LIMIT,
    recent_results: int = DEFAULT_RECENT_RESULTS,
) -> tuple[Player, ...]:
    """Players with the week's projection and their most recent results.

    `scoring_period` selects the projected week: ESPN returns that one and no
    other, and nothing beyond week 18. `player_ids` names an exact set and
    supersedes `limit`; without it the read is bounded, and ordered by how
    widely a player is owned.
    """
    payload = await http.get_json(
        operation=PLAYERS,
        url=_league_url(season, league_id),
        params={"view": "kona_player_info", "scoringPeriodId": scoring_period},
        fantasy_filter=json.dumps(
            player_stat_filter(
                season=season,
                scoring_period=scoring_period,
                recent_results=recent_results,
                player_ids=player_ids,
                pool_statuses=pool_statuses,
                limit=limit,
            )
        ),
    )
    return _parsed(PLAYERS, payload, parse_players)
