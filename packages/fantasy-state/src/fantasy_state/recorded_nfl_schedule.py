"""The NFL's season schedule as the recorder kept it, as of any of its reads."""

from espn_fantasy import NflSeasonSchedule, recorded_nfl_schedule

from .history import NFL_CLUB, NFL_GAME, SqliteHistory


def nfl_schedule_at(
    history: SqliteHistory, *, season: int, at: int
) -> NflSeasonSchedule | None:
    """The season's games and byes as they stood at attempt `at`, or None
    where the recorder had kept no club that season by then."""
    clubs = history.nfl_schedule(season=season, kind=NFL_CLUB, at=at)
    if not clubs:
        return None
    games = history.nfl_schedule(season=season, kind=NFL_GAME, at=at)
    return recorded_nfl_schedule(clubs.values(), games.values())
