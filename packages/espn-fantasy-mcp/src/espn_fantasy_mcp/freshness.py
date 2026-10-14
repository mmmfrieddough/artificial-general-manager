"""Whether a projection shown has taken in its player's most recent game."""

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from espn_fantasy import POSITION_NAMES, NflSeasonSchedule, Player, StatLine
from fantasy_engine.projection_freshness import (
    Game,
    Kicker,
    Line,
    Verdict,
    kicker_verdicts,
    verdicts,
)
from fantasy_state import ProjectionSnapshot, SnapshotPlayer

type Freshness = Verdict | Literal["unchecked"]

type FreshnessOf = Callable[[int, int], Freshness]
"""A projection's freshness from its player's NFL team and position."""

COMING_WEEKS = 2
"""Weeks past the played one whose projected roles are compared with it. A
second week keeps a bye from leaving a player without one, and evens out one
week's matchup."""


@dataclass(frozen=True)
class WeekAssessment:
    """Each game of the played week's verdict, for its players and for its
    kickers, by the NFL teams playing in it."""

    by_team: Mapping[int, tuple[Verdict, Verdict]]

    @property
    def settled(self) -> bool:
        return all(found == ("settled", "settled") for found in self.by_team.values())

    def of(self, team_id: int, position_id: int) -> Verdict:
        # A team with no game that week last played the week before, which
        # settled before this one began.
        players, kickers = self.by_team.get(team_id, ("settled", "settled"))
        return kickers if POSITION_NAMES.get(position_id) == "K" else players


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


def _coming(player: Player, *, season: int, week: int) -> list[tuple[float, float]]:
    """His projected usage in each coming week he has a projection for."""
    found = []
    for later in range(week + 1, week + COMING_WEEKS + 1):
        line = player.pregame_projection(season=season, scoring_period=later)
        usage = _usage(line)
        if usage is not None:
            found.append(usage)
    return found


def _then(snapshot: ProjectionSnapshot | None, player: Player) -> SnapshotPlayer | None:
    return None if snapshot is None else snapshot.players.get(player.player_id)


def _kicker(
    kept: SnapshotPlayer, player: Player, *, season: int, week: int
) -> Kicker | None:
    """His projected points then and now, for the first coming week both hold."""
    for later in range(week + 1, week + COMING_WEEKS + 1):
        line = player.pregame_projection(season=season, scoring_period=later)
        if later in kept.weeks and line is not None and line.points is not None:
            return Kicker(then=kept.weeks[later][2], now=line.points)
    return None


def assess(
    players: Sequence[Player],
    nfl: NflSeasonSchedule,
    *,
    season: int,
    week: int,
    now: datetime,
    snapshots: Mapping[int, ProjectionSnapshot],
) -> WeekAssessment | None:
    """`players` carry their projection for `week` and the weeks after it, and
    their result for `week`. `snapshots` are the games' own, by game id. Nothing
    comes back where no game had a player to judge it by, which is a read that
    did not carry what this needs rather than a week to call."""
    kickoffs = {
        game.game_id: (game, game.kickoff)
        for game in nfl.games.values()
        if game.scoring_period == week and game.kickoff is not None
    }
    lines: dict[int, tuple[list[Line], list[Line]]] = {
        game_id: ([], []) for game_id in kickoffs
    }
    kickers: dict[int, list[Kicker]] = {game_id: [] for game_id in kickoffs}
    for player in players:
        game = nfl.games.get((player.pro_team_id, week))
        if game is None or game.game_id not in lines:
            continue
        kept = _then(snapshots.get(game.game_id), player)
        if kept is not None and POSITION_NAMES.get(player.default_position_id) == "K":
            kicker = _kicker(kept, player, season=season, week=week)
            if kicker is not None:
                kickers[game.game_id].append(kicker)
        projected = _usage(
            player.pregame_projection(season=season, scoring_period=week)
        )
        actual = _usage(player.weekly_result(season=season, scoring_period=week))
        coming = _coming(player, season=season, week=week)
        if projected is None or actual is None or not coming:
            continue
        for i, collected in enumerate(lines[game.game_id]):
            collected.append(
                Line(
                    team=player.pro_team_id,
                    projected_last=projected[i],
                    actual_last=actual[i],
                    projected_next=statistics.mean(usage[i] for usage in coming),
                    projected_then=(
                        None
                        if kept is None
                        else statistics.mean(usage[i] for usage in kept.weeks.values())
                    ),
                )
            )
    if not any(targets for targets, _ in lines.values()):
        return None
    judged = []
    for game_id, (_, kickoff) in kickoffs.items():
        snapshot = snapshots.get(game_id)
        judged.append(
            Game(
                id=str(game_id),
                kickoff=kickoff,
                end=None if snapshot is None else _instant(snapshot.ended_at),
                targets=tuple(lines[game_id][0]),
                carries=tuple(lines[game_id][1]),
                snapshot=None if snapshot is None else _instant(snapshot.taken_at),
                kickers=tuple(kickers[game_id]),
            )
        )
    found, for_kickers = verdicts(judged, now), kicker_verdicts(judged, now)
    by_team: dict[int, tuple[Verdict, Verdict]] = {}
    for game_id, (game, _) in kickoffs.items():
        both = (found[str(game_id)][0], for_kickers[str(game_id)][0])
        by_team[game.home_team_id] = by_team[game.away_team_id] = both
    return WeekAssessment(by_team=by_team)


def _instant(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)
