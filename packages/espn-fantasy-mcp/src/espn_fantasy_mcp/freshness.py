"""Whether the projections a result shows have taken in their players' last
game."""

import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from espn_fantasy import NflGame, NflSeasonSchedule, Player, StatLine
from fantasy_engine.projection_freshness import (
    Game,
    Line,
    Verdict,
    kicker_verdicts,
    verdicts,
)

COMING_WEEKS = 2
"""Weeks past the played one whose projected roles are compared with it. A
second week keeps a bye from leaving a player without one, and evens out one
week's matchup."""


@dataclass(frozen=True)
class PendingGame:
    """A game of the played week whose result the projections after it may not
    hold yet."""

    game: str
    players: Verdict
    kickers: Verdict
    reason: str


@dataclass(frozen=True)
class ProjectionFreshness:
    played_week: int
    pending: tuple[PendingGame, ...]
    unchecked: str | None
    """Why nothing could be said, where the check could not run."""


@dataclass(frozen=True)
class WeekAssessment:
    """Every game of the played week that has not settled, by the NFL teams
    playing in it."""

    played_week: int
    pending: dict[int, PendingGame]

    def for_teams(self, teams: Iterable[int]) -> ProjectionFreshness | None:
        shown = {
            self.pending[t].game: self.pending[t] for t in teams if t in self.pending
        }
        if not shown:
            return None
        return ProjectionFreshness(
            played_week=self.played_week,
            pending=tuple(shown[name] for name in sorted(shown)),
            unchecked=None,
        )


def played_week(nfl: NflSeasonSchedule, now: datetime) -> int | None:
    """The latest week with a game already kicked off."""
    return max(
        (
            game.scoring_period
            for game in nfl.games.values()
            if game.kickoff is not None and game.kickoff <= now
        ),
        default=None,
    )


def _usage(line: StatLine | None) -> tuple[float, float] | None:
    if line is None or line.targets is None or line.carries is None:
        return None
    return (line.targets, line.carries)


def _game_name(game: NflGame, nfl: NflSeasonSchedule) -> str:
    def abbrev(team_id: int) -> str:
        team = nfl.teams.get(team_id)
        return f"NFL team {team_id}" if team is None else team.abbrev

    return f"{abbrev(game.away_team_id)}@{abbrev(game.home_team_id)}"


def _coming(player: Player, *, season: int, week: int) -> list[tuple[float, float]]:
    """His projected usage in each coming week he has a projection for."""
    found = []
    for later in range(week + 1, week + COMING_WEEKS + 1):
        line = player.pregame_projection(season=season, scoring_period=later)
        usage = _usage(line)
        if usage is not None:
            found.append(usage)
    return found


def assess(
    players: Sequence[Player],
    nfl: NflSeasonSchedule,
    *,
    season: int,
    week: int,
    now: datetime,
) -> WeekAssessment | None:
    """`players` carry their projection for `week` and the weeks after it, and
    their result for `week`. Nothing comes back where no game had a player to
    judge it by, which is a read that did not carry what this needs rather
    than a week to call."""
    kickoffs = {
        game.game_id: (game, game.kickoff)
        for game in nfl.games.values()
        if game.scoring_period == week and game.kickoff is not None
    }
    lines: dict[int, tuple[list[Line], list[Line]]] = {
        game_id: ([], []) for game_id in kickoffs
    }
    for player in players:
        game = nfl.games.get((player.pro_team_id, week))
        projected = _usage(
            player.pregame_projection(season=season, scoring_period=week)
        )
        actual = _usage(player.weekly_result(season=season, scoring_period=week))
        coming = _coming(player, season=season, week=week)
        if game is None or game.game_id not in lines:
            continue
        if projected is None or actual is None or not coming:
            continue
        for i, kept in enumerate(lines[game.game_id]):
            kept.append(
                Line(
                    team=player.pro_team_id,
                    projected_last=projected[i],
                    actual_last=actual[i],
                    projected_next=statistics.mean(usage[i] for usage in coming),
                )
            )
    if not any(targets for targets, _ in lines.values()):
        return None
    judged = [
        Game(
            id=str(game_id),
            kickoff=kickoff,
            end=None,
            targets=tuple(lines[game_id][0]),
            carries=tuple(lines[game_id][1]),
        )
        for game_id, (_, kickoff) in kickoffs.items()
    ]
    found, kickers = verdicts(judged, now), kicker_verdicts(judged, now)
    pending: dict[int, PendingGame] = {}
    for game_id, (game, _) in kickoffs.items():
        verdict, reason = found[str(game_id)]
        if verdict == "settled":
            continue
        entry = PendingGame(
            game=_game_name(game, nfl),
            players=verdict,
            kickers=kickers[str(game_id)][0],
            reason=reason,
        )
        pending[game.home_team_id] = pending[game.away_team_id] = entry
    return WeekAssessment(played_week=week, pending=pending)
