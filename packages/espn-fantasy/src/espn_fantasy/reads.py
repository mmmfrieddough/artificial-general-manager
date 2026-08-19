"""Semantic schedule reads, and the ESPN addresses and views behind them."""

from .matchups import LeagueSchedule, parse_league_schedule
from .nfl_games import NflSeasonSchedule, parse_nfl_season_schedule
from .transport import EspnHttpClient, EspnUnavailableError

READS_BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
LEAGUE_SCHEDULE = "league_schedule"
NFL_SCHEDULE = "nfl_schedule"


async def read_league_schedule(
    http: EspnHttpClient, *, season: int, league_id: int
) -> LeagueSchedule:
    """Every matchup of the season, with the period in progress scored."""
    payload = await http.get_json(
        operation=LEAGUE_SCHEDULE,
        url=f"{READS_BASE}/seasons/{season}/segments/0/leagues/{league_id}",
        params={"view": ["mMatchupScore", "mSettings"]},
    )
    try:
        return parse_league_schedule(payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise EspnUnavailableError(LEAGUE_SCHEDULE, f"unusable body: {exc}") from exc


async def read_nfl_season_schedule(
    http: EspnHttpClient, *, season: int
) -> NflSeasonSchedule:
    """Kickoffs, byes, and lock eligibility for the whole NFL season."""
    payload = await http.get_json(
        operation=NFL_SCHEDULE,
        url=f"{READS_BASE}/seasons/{season}",
        params={"view": "proTeamSchedules_wl"},
    )
    try:
        return parse_nfl_season_schedule(payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise EspnUnavailableError(NFL_SCHEDULE, f"unusable body: {exc}") from exc
