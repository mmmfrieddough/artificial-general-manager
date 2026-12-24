"""The installation these tools read against, and the ESPN bodies behind it."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    HISTORY_PATH_VARIABLE,
    OBSERVATIONS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    STATE_PATH_VARIABLE,
)

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
SWID = "{SWID}"

MEMBERS = [{"id": SWID, "firstName": "Sam", "lastName": "Owner"}]

KANSAS_CITY = 12
DETROIT = 8
CHICAGO = 3

GAME_WEEK = 5
"""The scoring period the roster and player suites both project. Kansas City
plays at Detroit in it and Chicago takes its bye; a team absent from
`proTeams` is the third thing a player's week can be."""

KICKOFF = datetime(2026, 10, 11, 17, 0, tzinfo=UTC)

BEFORE_KICKOFF = KICKOFF - timedelta(days=1)
"""When the suites read, unless they ask otherwise: no game has a result yet,
so no projection waits on one."""

NFL_GAME: dict[str, Any] = {
    "id": 401772911,
    "scoringPeriodId": GAME_WEEK,
    "homeProTeamId": DETROIT,
    "awayProTeamId": KANSAS_CITY,
    "startTimeTBD": False,
    "date": int(KICKOFF.timestamp() * 1000),
    "validForLocking": True,
}

NFL_BODY: dict[str, Any] = {
    "settings": {
        "proTeams": [
            {
                "id": KANSAS_CITY,
                "abbrev": "KC",
                "byeWeek": 6,
                "proGamesByScoringPeriod": {str(GAME_WEEK): [NFL_GAME]},
            },
            {
                "id": DETROIT,
                "abbrev": "DET",
                "byeWeek": 8,
                "proGamesByScoringPeriod": {str(GAME_WEEK): [NFL_GAME]},
            },
            {"id": CHICAGO, "abbrev": "CHI", "byeWeek": GAME_WEEK},
        ]
    }
}


def league_body(
    *,
    scoring_period: int,
    lineup_slot_counts: dict[str, int],
    scoring_items: list[dict[str, Any]] | None = None,
    size: int = 10,
    current_matchup: int = 3,
    first_period: int = 2,
    final_period: int = 16,
    playoff_teams: int = 6,
    uses_budget: bool = False,
) -> dict[str, Any]:
    """One league's `mSettings` body, varying only where a test needs it to."""
    return {
        "id": LEAGUE_ID,
        "seasonId": SEASON,
        "scoringPeriodId": scoring_period,
        "status": {
            "currentMatchupPeriod": current_matchup,
            "firstScoringPeriod": first_period,
            "finalScoringPeriod": final_period,
            "isActive": True,
        },
        "settings": {
            "name": "Synthetic",
            "size": size,
            "scoringSettings": {
                "matchupTieRule": "NONE",
                "matchupTieRuleBy": 0,
                "playoffMatchupTieRule": "NONE",
                "playoffMatchupTieRuleBy": 0,
                "scoringType": "H2H_POINTS",
                "scoringItems": scoring_items or [],
            },
            "scheduleSettings": {
                "playoffTeamCount": playoff_teams,
                "playoffSeedingRule": "TOTAL_POINTS_SCORED",
                "playoffReseed": False,
                "consolationLadderDisabled": False,
                "divisions": [{"id": 0, "name": "League Standings"}],
            },
            "rosterSettings": {
                "lineupSlotCounts": lineup_slot_counts,
                "positionLimits": {"0": 0, "1": 4, "2": 8, "4": 3, "5": 1, "6": -1},
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "rosterLocktimeType": "INDIVIDUAL_GAME",
                "isUsingUndroppableList": True,
            },
            "acquisitionSettings": {
                "acquisitionType": "WAIVERS_TRADITIONAL",
                "waiverOrderReset": True,
                "waiverHours": 24,
                "waiverProcessDays": ["WEDNESDAY"],
                "waiverProcessHour": 9,
                "isUsingAcquisitionBudget": uses_budget,
                "acquisitionBudget": 100,
                "minimumBid": 0,
                "acquisitionLimit": -1,
                "matchupAcquisitionLimit": -1,
                "matchupLimitPerScoringPeriod": False,
                "transactionLockingEnabled": False,
                "finalPlaceTransactionEligible": 0,
            },
            "tradeSettings": {
                "deadlineDate": 1788224400000,
                "max": -1,
                "revisionHours": 24,
                "vetoVotesRequired": 4,
            },
        },
    }


def roster_body(slots: dict[int, int], *, team_id: int = TEAM_ID) -> dict[str, Any]:
    """One team's `mRoster` body, each player against the slot he holds and
    carrying only what `parse_roster` reads."""
    return {
        "id": team_id,
        "roster": {
            "entries": [
                {
                    "playerId": player_id,
                    "lineupSlotId": slot,
                    "status": "NORMAL",
                    "injuryStatus": "NORMAL",
                    "playerPoolEntry": {
                        "id": player_id,
                        "status": "ONTEAM",
                        "onTeamId": team_id,
                        "lineupLocked": False,
                        "rosterLocked": False,
                        "tradeLocked": False,
                        "player": {
                            "id": player_id,
                            "fullName": f"Player {player_id}",
                            "defaultPositionId": 2,
                            "eligibleSlots": [0, 2, 20],
                            "proTeamId": KANSAS_CITY,
                            "injured": False,
                            "droppable": True,
                            "stats": [],
                        },
                    },
                }
                for player_id, slot in slots.items()
            ]
        },
    }


def rosters_body(teams: dict[int, dict[int, int]]) -> dict[str, Any]:
    """The league-level `mRoster` body, one team's roster per entry."""
    return {
        "teams": [
            roster_body(slots, team_id=team_id) for team_id, slots in teams.items()
        ]
    }


def named_players_body(players: dict[int, tuple[str, int, int]]) -> dict[str, Any]:
    return {
        "players": [
            {
                "id": player_id,
                "status": "FREEAGENT",
                "onTeamId": 0,
                "lineupLocked": False,
                "rosterLocked": False,
                "tradeLocked": False,
                "player": {
                    "id": player_id,
                    "fullName": name,
                    "defaultPositionId": position,
                    "eligibleSlots": [],
                    "proTeamId": pro_team,
                    "injured": False,
                    "droppable": True,
                    "stats": [],
                },
            }
            for player_id, (name, position, pro_team) in players.items()
        ]
    }


def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bind an installation to the league above, with credentials to read it."""
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": TEAM_ID})
    )
    credentials = tmp_path / "espn-credentials.json"
    credentials.write_text(json.dumps({"swid": SWID, "espn_s2": "SYNTHETIC"}))
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(credentials))
    # The default for each is the user's own state directory.
    monkeypatch.setenv(OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "durable.sqlite3"))
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))
    monkeypatch.setenv(HISTORY_PATH_VARIABLE, str(tmp_path / "history.sqlite3"))
