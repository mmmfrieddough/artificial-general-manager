"""The installation these tools read against, and the ESPN bodies behind it."""

import json
from pathlib import Path
from typing import Any

import pytest
from fantasy_state import CREDENTIALS_PATH_VARIABLE, PROFILE_PATH_VARIABLE

SEASON = 2026
LEAGUE_ID = 9998887
TEAM_ID = 4
SWID = "{SWID}"

MEMBERS = [{"id": SWID, "firstName": "Sam", "lastName": "Owner"}]

KANSAS_CITY = 12
DETROIT = 8
NFL_BODY: dict[str, Any] = {
    "settings": {
        "proTeams": [
            {"id": KANSAS_CITY, "abbrev": "KC", "byeWeek": 6},
            {"id": DETROIT, "abbrev": "DET", "byeWeek": 8},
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
                "scoringType": "H2H_POINTS",
                "scoringItems": scoring_items or [],
            },
            "scheduleSettings": {"playoffTeamCount": playoff_teams},
            "rosterSettings": {
                "lineupSlotCounts": lineup_slot_counts,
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
                "isUsingAcquisitionBudget": False,
                "acquisitionBudget": 100,
                "minimumBid": 0,
                "acquisitionLimit": -1,
                "matchupAcquisitionLimit": -1,
                "matchupLimitPerScoringPeriod": False,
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
                            "stats": [],
                        },
                    },
                }
                for player_id, slot in slots.items()
            ]
        },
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
