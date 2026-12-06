"""A replacement quarterback's own history for the backup estimate: the week
ESPN last projected him with real volume, read from its stored seasons."""

from espn_fantasy import (
    LAST_PROJECTED_WEEK,
    NFL_SCHEDULE_MAX_AGE,
    Player,
    read_nfl_season_schedule,
    read_player_season,
    read_template_players,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_engine import Position
from fantasy_engine.promoted_line import ATTEMPTS, CARRIES, RUSHING_YARDS, Listed
from fantasy_engine.promoted_passer import LEAD_PASSER, History, history, league

from .estimates import club_lines, clubs_in, played_for

FIRST_SEASON = 2018
"""The earliest season read, the first the stand-ins were fitted with a
history from."""

FINISHED_MAX_AGE = 30 * 86400.0
"""A finished season's lines no longer change."""


async def passer_history(
    espn: EspnHttpClient,
    *,
    player_id: int,
    season: int,
    week: int,
    through: int,
    max_age: float,
) -> History | None:
    """His history from the most recent week before `week` of `season` in
    which ESPN projected him a passer line of real volume, as far back as
    2018, his yards per carry stepped through his games since up to his
    club's last, in week `through`, where that week is this season's. Nothing
    where he has none, or where ESPN gives no usable answer, which leaves the
    stand-ins their form for a replacement without one."""
    try:
        return await _search(
            espn,
            player_id=player_id,
            season=season,
            week=week,
            through=through,
            max_age=max_age,
        )
    except EspnTransportError:
        return None


async def _search(
    espn: EspnHttpClient,
    *,
    player_id: int,
    season: int,
    week: int,
    through: int,
    max_age: float,
) -> History | None:
    for year in range(season, FIRST_SEASON - 1, -1):
        record = await read_player_season(
            espn,
            season=year,
            player_id=player_id,
            max_age=max_age if year == season else FINISHED_MAX_AGE,
        )
        if record is None:
            continue
        weeks = (
            range(week - 1, 0, -1)
            if year == season
            else range(LAST_PROJECTED_WEEK, 0, -1)
        )
        for found in weeks:
            line = record.pregame_projection(season=year, scoring_period=found)
            if line is not None and line.components.get(ATTEMPTS, 0.0) >= LEAD_PASSER:
                return await _history(
                    espn,
                    record,
                    year=year,
                    week=found,
                    through=through if year == season else None,
                    max_age=max_age if year == season else FINISHED_MAX_AGE,
                )
    return None


async def _history(
    espn: EspnHttpClient,
    record: Player,
    *,
    year: int,
    week: int,
    through: int | None,
    max_age: float,
) -> History | None:
    nfl = await read_nfl_season_schedule(
        espn, season=year, max_age=max(max_age, NFL_SCHEDULE_MAX_AGE)
    )
    games = sorted(
        {game.game_id for (_, played), game in nfl.games.items() if played == week}
    )
    pool = await read_template_players(
        espn,
        season=year,
        scoring_period=week,
        also_projected=(),
        recent_results=1,
        results_of=games,
        max_age=max_age,
    )
    lines = {
        club: club_lines(players, season=year, week=week)
        for club, players in clubs_in(pool.players, season=year, week=week).items()
    }
    week_league = league(lines.values())
    if week_league is None:
        return None
    read = next(
        (player for player in pool.players if player.player_id == record.player_id),
        record,
    )
    club = dict(lines.get(played_for(read, season=year, week=week), {}))
    if record.player_id not in club:
        own = record.pregame_projection(season=year, scoring_period=week)
        assert own is not None
        club[record.player_id] = Listed(position=Position.QB, stats=own.components)
    steps = []
    for game_week in range(week, (through or week - 1) + 1):
        projected = record.pregame_projection(season=year, scoring_period=game_week)
        result = record.weekly_result(season=year, scoring_period=game_week)
        if (
            projected is not None
            and projected.components.get(CARRIES, 0.0) > 0
            and result is not None
            and result.components.get(CARRIES, 0.0) > 0
        ):
            steps.append(
                (result.components[CARRIES], result.components.get(RUSHING_YARDS, 0.0))
            )
    return history(record.player_id, club=club, league=week_league, games=steps)
