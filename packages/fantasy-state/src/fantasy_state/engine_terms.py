"""ESPN's records in the terms the engine decides lineups in."""

from collections.abc import Mapping

from espn_fantasy import POSITION_NAMES, NflSeasonSchedule, Player, TeamWeekKind
from fantasy_engine import PlayerGame, Position

POSITIONS: Mapping[int, Position] = {
    position_id: Position(name.replace("/", ""))
    for position_id, name in POSITION_NAMES.items()
}
"""The engine's position for each of ESPN's `defaultPositionId`s. A player
whose id is missing plays a position the engine does not score."""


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
