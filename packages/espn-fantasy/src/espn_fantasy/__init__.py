"""ESPN Fantasy league-API integration."""

from .credentials import CredentialProvider, EspnCredentials
from .draft import DraftPick, DraftRecord, DraftSchedule
from .league import (
    AcquisitionRules,
    League,
    RosterStructure,
    ScoringRule,
    TradeRules,
)
from .matchups import LeagueSchedule, Matchup, MatchupSide
from .nfl_games import NflGame, NflSeasonSchedule, ProTeam, TeamWeek, TeamWeekKind
from .players import (
    Player,
    StatHorizon,
    StatKind,
    StatLine,
    StatSurface,
)
from .reads import (
    read_draft_record,
    read_draft_schedule,
    read_league,
    read_league_schedule,
    read_nfl_season_schedule,
    read_players,
    read_roster,
    read_rosters,
    read_teams,
)
from .rosters import Roster, RosterEntry
from .teams import Team, TeamRecord
from .writes import (
    WriteAccepted,
    WriteNotSubmitted,
    WriteRejected,
    WriteResult,
    WriteUnknown,
    submit_write,
)

__all__ = [
    "AcquisitionRules",
    "CredentialProvider",
    "DraftPick",
    "DraftRecord",
    "DraftSchedule",
    "EspnCredentials",
    "League",
    "LeagueSchedule",
    "Matchup",
    "MatchupSide",
    "NflGame",
    "NflSeasonSchedule",
    "Player",
    "ProTeam",
    "Roster",
    "RosterEntry",
    "RosterStructure",
    "ScoringRule",
    "StatHorizon",
    "StatKind",
    "StatLine",
    "StatSurface",
    "Team",
    "TeamRecord",
    "TeamWeek",
    "TeamWeekKind",
    "TradeRules",
    "WriteAccepted",
    "WriteNotSubmitted",
    "WriteRejected",
    "WriteResult",
    "WriteUnknown",
    "read_draft_record",
    "read_draft_schedule",
    "read_league",
    "read_league_schedule",
    "read_nfl_season_schedule",
    "read_players",
    "read_roster",
    "read_rosters",
    "read_teams",
    "submit_write",
]
