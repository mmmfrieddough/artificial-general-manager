"""ESPN Fantasy league-API integration."""

from .activity import ActivityMessage, ActivityTopic
from .connection import (
    ConnectionCheck,
    ConnectionHealth,
    ConnectionIdentity,
    check_connection,
)
from .credentials import (
    CredentialProvider,
    EspnCredentials,
    install_credentials,
    load_credentials,
    staged_credentials,
)
from .draft import DraftPick, DraftRecord, DraftSchedule
from .files import replace_json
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
    LAST_PROJECTED_WEEK,
    PlayerRead,
    read_draft_board,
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
from .writes import BoardWriteRefusal, classify_board_write_refusal, write_draft_board

__all__ = [
    "LAST_PROJECTED_WEEK",
    "AcquisitionRules",
    "ActivityMessage",
    "ActivityTopic",
    "BoardWriteRefusal",
    "ConnectionCheck",
    "ConnectionHealth",
    "ConnectionIdentity",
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
    "PlayerRead",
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
    "check_connection",
    "classify_board_write_refusal",
    "install_credentials",
    "load_credentials",
    "read_draft_board",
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
    "replace_json",
    "resolutions",
    "staged_credentials",
    "trade_inbox",
    "write_draft_board",
]
