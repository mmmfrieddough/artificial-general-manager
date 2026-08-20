"""ESPN Fantasy league-API integration."""

from .activity import ActivityMessage, ActivityTopic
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
    read_pending_transactions,
    read_players,
    read_recent_activity,
    read_roster,
    read_rosters,
    read_teams,
    read_transactions,
)
from .rosters import Roster, RosterEntry
from .teams import Team, TeamRecord
from .transactions import (
    TradeInbox,
    Transaction,
    TransactionItem,
    resolutions,
    trade_inbox,
)
from .writes import (
    BoardWriteRefusal,
    BoardWriteWindow,
    board_write_window,
    classify_board_write_refusal,
)

__all__ = [
    "AcquisitionRules",
    "ActivityMessage",
    "ActivityTopic",
    "BoardWriteRefusal",
    "BoardWriteWindow",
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
    "TradeInbox",
    "TradeRules",
    "Transaction",
    "TransactionItem",
    "board_write_window",
    "classify_board_write_refusal",
    "read_draft_record",
    "read_draft_schedule",
    "read_league",
    "read_league_schedule",
    "read_nfl_season_schedule",
    "read_pending_transactions",
    "read_players",
    "read_recent_activity",
    "read_roster",
    "read_rosters",
    "read_teams",
    "read_transactions",
    "resolutions",
    "trade_inbox",
]
