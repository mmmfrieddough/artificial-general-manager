"""ESPN's records in the terms the engine decides lineups and scores in."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from espn_fantasy import (
    POSITION_NAMES,
    League,
    NflSeasonSchedule,
    Player,
    ScoringRule,
    TeamWeekKind,
)
from fantasy_engine import PlayerGame, Position
from fantasy_engine.playing_chance import Health, miss_chance
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.scoring import score

POSITIONS: Mapping[int, Position] = {
    position_id: Position(name.replace("/", ""))
    for position_id, name in POSITION_NAMES.items()
}
"""The engine's position for each of ESPN's `defaultPositionId`s. A player
whose id is missing plays a position the engine does not score."""


EASTERN = ZoneInfo("America/New_York")
"""The clock ESPN's nightly runs and the NFL's injury reports keep."""

RUN_HOUR = 3
"""The hour of ESPN's nightly run, Eastern."""


def turnover(schedule: NflSeasonSchedule, period: int) -> datetime | None:
    """When ESPN moves the league past `period` and lifts its roster locks:
    the first Tuesday run after the period's last kickoff."""
    kickoffs = [
        game.kickoff
        for team in schedule.teams
        if (game := schedule.team_week(team, period).game) and game.kickoff
    ]
    if not kickoffs:
        return None
    last = max(kickoffs).astimezone(EASTERN)
    tuesday = (last + timedelta(days=(1 - last.weekday()) % 7)).replace(
        hour=RUN_HOUR, minute=0, second=0, microsecond=0
    )
    return tuesday if tuesday > last else tuesday + timedelta(weeks=1)


def position_limits(league: League) -> Mapping[Position, int]:
    """The league's limit at each position the engine counts, leaving out a
    position with none."""
    return {
        position: limit
        for position_id, limit in league.roster.position_limits.items()
        if limit is not None and (position := POSITIONS.get(position_id)) is not None
    }


def player_game(
    schedule: NflSeasonSchedule,
    player: Player,
    *,
    scoring_period: int,
    locked: bool,
) -> PlayerGame | None:
    """The game this player's lock is read from, or nothing on a bye.

    A week the schedule has not published is not a bye: it carries no kickoff,
    which reads as movable now at an hour nobody can state yet. `locked` is the
    platform's own flag for the action being taken, which ESPN reports
    separately for a lineup change and for a roster move.

    A player ESPN lists under no NFL club has no kickoff either.
    """
    week = schedule.team_week(player.pro_team_id, scoring_period)
    if week.kind in (TeamWeekKind.BYE, TeamWeekKind.NO_CLUB):
        return None
    return PlayerGame(
        kickoff=None if week.game is None else week.game.kickoff,
        reported_locked=locked,
    )


def to_come(
    schedule: NflSeasonSchedule, player: Player, week: int, *, now: datetime
) -> bool:
    """Whether his club has a game that week still to kick off."""
    game = player_game(schedule, player, scoring_period=week, locked=False)
    return game is not None and (game.kickoff is None or game.kickoff > now)


def miss_chances(
    schedule: NflSeasonSchedule,
    player: Player,
    health: Health,
    weeks: Iterable[int],
    *,
    current: int,
    now: datetime,
) -> dict[int, float]:
    """His chance of missing his club's game in each of these weeks, leaving out
    any with no game still to kick off."""
    return {
        week: miss_chance(
            health,
            sum(
                earlier == health.since or to_come(schedule, player, earlier, now=now)
                for earlier in range(current, week)
            ),
        )
        for week in weeks
        if to_come(schedule, player, week, now=now)
    }


PER_GAME_YARDS = frozenset({22, 40, 61})
"""Passing, rushing and receiving yards over ESPN's games-played figure, which
is fractional for a player in doubt. A rule on one would score his yards again,
scaled by that figure, so no sum counts them."""


def scoring(rules: Sequence[ScoringRule]) -> dict[int, Rule]:
    """A league's points-per-unit rules, leaving out any settled by ranking."""
    return {
        rule.stat_id: Rule(points=rule.points, overrides=rule.points_overrides)
        for rule in rules
        if not rule.is_reverse
    }


def league_points(
    stats: Mapping[int, float], rules: Mapping[int, Rule], position_id: int | None
) -> float:
    """A stat line's points under a league's rules, for a player at a position,
    or at none where his position is unknown. An override is keyed by the
    player's default position, as ESPN's own page scores one, and not by his
    lineup slot: a wide receiver's slot shares its id with the tight end."""
    return score(
        {stat: value for stat, value in stats.items() if stat not in PER_GAME_YARDS},
        rules,
        position_ids=() if position_id is None else (position_id,),
    )
