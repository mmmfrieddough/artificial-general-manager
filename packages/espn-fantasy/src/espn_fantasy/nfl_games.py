"""NFL games, byes, and the lock signal, from ESPN's season schedule document.

The document is per NFL team: every scoring period the team plays, plus the
week it declares as that team's bye.
"""

from collections.abc import Iterable, Mapping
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

_GAMES = "proGamesByScoringPeriod"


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


@dataclass(frozen=True, slots=True)
class NflScheduleRecords:
    """The season schedule as ESPN gives it: each club's record with its games
    left out, and each game's record once, however many clubs list it."""

    teams: Mapping[int, Mapping[str, Any]]
    games: Mapping[int, Mapping[str, Any]]


def _records(payload: Any) -> NflScheduleRecords:
    pro_teams = ((payload or {}).get("settings") or {}).get("proTeams")
    if not pro_teams:
        raise ValueError("no NFL teams for the season")
    return NflScheduleRecords(
        teams={
            team["id"]: {key: value for key, value in team.items() if key != _GAMES}
            for team in pro_teams
        },
        games={
            game["id"]: game
            for team in pro_teams
            for scheduled in (team.get(_GAMES) or {}).values()
            for game in scheduled
        },
    )


def parse_nfl_schedule_records(payload: Any) -> NflScheduleRecords:
    records = _records(payload)
    # Refused where the schedule cannot be built from them, so what is kept
    # always rebuilds it.
    recorded_nfl_schedule(records.teams.values(), records.games.values())
    return records


def recorded_nfl_schedule(
    teams: Iterable[Mapping[str, Any]], games: Iterable[Mapping[str, Any]]
) -> NflSeasonSchedule:
    """The season's games and byes from each club's record and each game's."""
    clubs: dict[int, ProTeam] = {}
    for team in teams:
        team_id = team["id"]
        # The free-agent placeholder team reports week 0, which is no bye.
        bye_week = team.get("byeWeek") or None
        clubs[team_id] = ProTeam(
            team_id=team_id, abbrev=team["abbrev"], bye_week=bye_week
        )
    scheduled: dict[tuple[int, int], NflGame] = {}
    for game in games:
        parsed = NflGame(
            game_id=game["id"],
            scoring_period=game["scoringPeriodId"],
            home_team_id=game["homeProTeamId"],
            away_team_id=game["awayProTeamId"],
            kickoff=_kickoff(game),
            valid_for_locking=game["validForLocking"],
        )
        # Keyed off the game rather than the club listing it, so a game listed
        # under only one side still answers for both.
        scheduled[(parsed.home_team_id, parsed.scoring_period)] = parsed
        scheduled[(parsed.away_team_id, parsed.scoring_period)] = parsed
    return NflSeasonSchedule(teams=clubs, games=scheduled)


def parse_nfl_season_schedule(payload: Any) -> NflSeasonSchedule:
    """Build the season's games and byes from `proTeamSchedules_wl`."""
    records = _records(payload)
    return recorded_nfl_schedule(records.teams.values(), records.games.values())
