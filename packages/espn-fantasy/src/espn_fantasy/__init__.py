"""ESPN Fantasy league-API integration."""

from .credentials import CredentialProvider, EspnCredentials
from .matchups import LeagueSchedule, Matchup, MatchupSide
from .nfl_games import NflGame, NflSeasonSchedule, ProTeam, TeamWeek, TeamWeekKind
from .reads import read_league_schedule, read_nfl_season_schedule

__all__ = [
    "CredentialProvider",
    "EspnCredentials",
    "LeagueSchedule",
    "Matchup",
    "MatchupSide",
    "NflGame",
    "NflSeasonSchedule",
    "ProTeam",
    "TeamWeek",
    "TeamWeekKind",
    "read_league_schedule",
    "read_nfl_season_schedule",
]
