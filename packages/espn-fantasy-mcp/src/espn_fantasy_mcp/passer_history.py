"""A replacement quarterback's own history for the backup estimate: the week
ESPN last projected him with real volume, read from its stored seasons."""

from collections.abc import Mapping

from espn_fantasy import (
    LAST_PROJECTED_WEEK,
    Player,
    read_nfl_season_schedule,
    read_template_players,
)
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_engine import Position
from fantasy_engine.promoted_line import ATTEMPTS, Listed
from fantasy_engine.promoted_passer import LEAD_PASSER, History, history, league

from .estimates import club_lines, clubs_in, played_for

FIRST_SEASON = 2018
"""The earliest season read, the first the stand-ins were fitted with a
history from."""

FINISHED_MAX_AGE = 30 * 86400.0
"""A week already played, or a finished season, no longer changes."""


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
    `FIRST_SEASON` or the last season ESPN has no record of him, his yards per
    carry stepped through his games since up to his club's last, in week
    `through`, where that week is this season's. Nothing where he has none, or
    where ESPN gives no usable answer, which leaves the stand-ins their form
    for a replacement without one."""
    try:
        for year in range(season, FIRST_SEASON - 1, -1):
            current = year == season
            weeks = range(1, LAST_PROJECTED_WEEK + 1)
            read = await read_template_players(
                espn,
                season=year,
                scoring_period=1,
                also_projected=weeks[1:],
                recent_results=LAST_PROJECTED_WEEK,
                player_ids=[player_id],
                max_age=max_age if current else FINISHED_MAX_AGE,
            )
            record = next(
                (player for player in read.players if player.player_id == player_id),
                None,
            )
            if record is None:
                return None
            for found in range(week - 1, 0, -1) if current else reversed(weeks):
                line = record.pregame_projection(season=year, scoring_period=found)
                if (
                    line is not None
                    and line.components.get(ATTEMPTS, 0.0) >= LEAD_PASSER
                ):
                    return await _history(
                        espn,
                        record,
                        line.components,
                        year=year,
                        week=found,
                        through=through if current else None,
                    )
    except EspnTransportError:
        return None
    return None


async def _history(
    espn: EspnHttpClient,
    record: Player,
    line: Mapping[int, float],
    *,
    year: int,
    week: int,
    through: int | None,
) -> History | None:
    nfl = await read_nfl_season_schedule(espn, season=year, max_age=FINISHED_MAX_AGE)
    pool = await read_template_players(
        espn,
        season=year,
        scoring_period=week,
        also_projected=(),
        recent_results=1,
        results_of=nfl.game_ids(week),
        max_age=FINISHED_MAX_AGE,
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
    club.setdefault(record.player_id, Listed(position=Position.QB, stats=line))
    weeks = [
        (
            None if projected is None else projected.components,
            None if result is None else result.components,
        )
        for game_week in range(week, (through or week - 1) + 1)
        for projected, result in (
            (
                record.pregame_projection(season=year, scoring_period=game_week),
                record.weekly_result(season=year, scoring_period=game_week),
            ),
        )
    ]
    return history(record.player_id, club=club, league=week_league, weeks=weeks)
