"""NFL games, byes, and the lock signal, from ESPN's season schedule document.

The document is per NFL team: every scoring period the team plays, plus the
week it declares as that team's bye.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum, auto
from typing import Any


@dataclass(frozen=True, slots=True)
class NflGame:
    game_id: int
    scoring_period: int
    home_team_id: int
    away_team_id: int
    kickoff: datetime | None
    valid_for_locking: bool

    def opponent_of(self, team_id: int) -> int:
        if team_id == self.home_team_id:
            return self.away_team_id
        if team_id == self.away_team_id:
            return self.home_team_id
        raise ValueError(f"team {team_id} does not play game {self.game_id}")


@dataclass(frozen=True, slots=True)
class ProTeam:
    team_id: int
    abbrev: str
    bye_week: int | None


FREE_AGENT_TEAM = 0
"""ESPN's placeholder club, carrying every player no NFL team has."""


class TeamWeekKind(Enum):
    GAME = auto()
    BYE = auto()
    NO_CLUB = auto()
    """The placeholder club, so nothing is scheduled for him at all. A bye is
    a week off from a team he is on; this is no team."""

    UNKNOWN = auto()


@dataclass(frozen=True, slots=True)
class TeamWeek:
    kind: TeamWeekKind
    game: NflGame | None


@dataclass(frozen=True, slots=True)
class NflSeasonSchedule:
    teams: Mapping[int, ProTeam]
    games: Mapping[tuple[int, int], NflGame]
    """Keyed by NFL team id and scoring period. One game per team per week is
    what ESPN publishes and all this key admits.
    """

    def game_ids(self, scoring_period: int) -> list[int]:
        """The NFL games of one week."""
        return sorted(
            {
                game.game_id
                for (_, week), game in self.games.items()
                if week == scoring_period
            }
        )

    def team_week(self, team_id: int, scoring_period: int) -> TeamWeek:
        """What a team is doing in one week: playing, on bye, on no club at
        all, or not published."""
        if team_id == FREE_AGENT_TEAM:
            return TeamWeek(kind=TeamWeekKind.NO_CLUB, game=None)
        game = self.games.get((team_id, scoring_period))
        if game is not None:
            return TeamWeek(kind=TeamWeekKind.GAME, game=game)
        team = self.teams.get(team_id)
        if team is not None and team.bye_week == scoring_period:
            return TeamWeek(kind=TeamWeekKind.BYE, game=None)
        return TeamWeek(kind=TeamWeekKind.UNKNOWN, game=None)


def _kickoff(game: Mapping[str, Any]) -> datetime | None:
    """The scheduled kickoff, or nothing where ESPN has not set one.

    ESPN fills `date` either way: a game with `startTimeTBD` carries a
    placeholder in the small hours of that week's Sunday.
    """
    if game["startTimeTBD"]:
        return None
    return datetime.fromtimestamp(game["date"] / 1000, UTC)


def parse_nfl_season_schedule(payload: Any) -> NflSeasonSchedule:
    """Build the season's games and byes from `proTeamSchedules_wl`."""
    pro_teams = ((payload or {}).get("settings") or {}).get("proTeams")
    if not pro_teams:
        raise ValueError("no NFL teams for the season")

    teams: dict[int, ProTeam] = {}
    games: dict[tuple[int, int], NflGame] = {}
    for pro_team in pro_teams:
        team_id = pro_team["id"]
        # The free-agent placeholder team reports week 0, which is no bye.
        bye_week = pro_team.get("byeWeek") or None
        teams[team_id] = ProTeam(
            team_id=team_id, abbrev=pro_team["abbrev"], bye_week=bye_week
        )
        by_period = pro_team.get("proGamesByScoringPeriod") or {}
        for scheduled in by_period.values():
            for game in scheduled:
                parsed = NflGame(
                    game_id=game["id"],
                    scoring_period=game["scoringPeriodId"],
                    home_team_id=game["homeProTeamId"],
                    away_team_id=game["awayProTeamId"],
                    kickoff=_kickoff(game),
                    valid_for_locking=game["validForLocking"],
                )
                # Keyed off the game rather than the row it was found under, so
                # a game listed under only one side still answers for both.
                games[(parsed.home_team_id, parsed.scoring_period)] = parsed
                games[(parsed.away_team_id, parsed.scoring_period)] = parsed
    return NflSeasonSchedule(teams=teams, games=games)
