"""A team's starting lineup as the calculations read it, and the NFL games of
the period in play."""

from collections.abc import Mapping
from datetime import datetime

from espn_fantasy import (
    POSITION_NAMES,
    LeagueSchedule,
    NflGame,
    NflSeasonSchedule,
    Roster,
    RosterEntry,
    StatLine,
    TeamWeekKind,
)
from fantasy_engine import Position, Starter, WeekGame, starter_in_week
from fantasy_state import Participation, espn_availability, espn_participation

POSITIONS = {
    position_id: Position(name.replace("/", ""))
    for position_id, name in POSITION_NAMES.items()
}


def starting(roster: Roster, slots: Mapping[int, int]) -> list[RosterEntry]:
    return [entry for entry in roster.entries if entry.lineup_slot_id in slots]


def period_games(schedule: LeagueSchedule, nfl: NflSeasonSchedule) -> list[NflGame]:
    """Every NFL game in the weeks the current matchup period covers."""
    weeks = set(schedule.scoring_periods.get(schedule.current_matchup_period, ()))
    games = {
        game.game_id: game for (_, week), game in nfl.games.items() if week in weeks
    }
    return [games[game_id] for game_id in sorted(games)]


def _points(line: StatLine | None) -> float | None:
    return None if line is None else line.points


def starter(
    entry: RosterEntry,
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
    unprojected: float | None = None,
) -> Starter | None:
    """One starter as his game stands, or nothing where he cannot be read.
    `unprojected` stands in for a projection ESPN publishes none for, and
    without it such a starter cannot be read."""
    player = entry.player
    position = POSITIONS.get(player.default_position_id)
    team_week = nfl.team_week(player.pro_team_id, week)
    if position is None or team_week.kind is TeamWeekKind.UNKNOWN:
        return None
    game = team_week.game
    return starter_in_week(
        position,
        projection=(
            unprojected
            if (projected := _points(entry.projection)) is None
            else projected
        ),
        points=_points(entry.result),
        ruled_out=espn_participation(espn_availability(player, observed_at=now).status)
        is Participation.EXCLUDED,
        game=None
        if game is None
        else WeekGame(
            club=player.pro_team_id,
            facing=game.opponent_of(player.pro_team_id),
            share_played=played.get(game.game_id),
        ),
    )


def lineup(
    roster: Roster,
    slots: Mapping[int, int],
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
    unprojected: float | None = None,
) -> list[Starter] | None:
    """The starters as the roster has them set in `week`, the week its entries
    carry figures for, or nothing where one of them cannot be read."""
    starters = []
    for entry in starting(roster, slots):
        one = starter(entry, nfl, played, week=week, now=now, unprojected=unprojected)
        if one is None:
            return None
        starters.append(one)
    return starters
