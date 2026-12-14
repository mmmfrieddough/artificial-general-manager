"""ESPN bodies in the shapes the test league's activity feed was read in."""

from typing import Any

HAPPENED_AT = 1_791_133_680_000
"""Sunday October 4, 2026, 17:08 UTC."""

MEMBER = "{00000000-0000-4000-8000-000000000004}"
"""The member holding team 4, which is the installation's own."""

RIVAL = "{00000000-0000-4000-8000-000000000001}"
"""The member holding team 1."""

TRADE_PROCESSOR = "TradeTaskProcessor"

FREE_AGENT_ADD = 178
FREE_AGENT_DROP = 179
WAIVER_ADD = 180
WAIVER_DROP = 181
LINEUP = 188
TRADE_ACCEPTED = 224
TRADE_OFFERED = 230
TRADE_VETO_VOTE = 236
TRADE_EXECUTED = 244
DROP_ALONE = 239
LEAGUE_MANAGER_VETO = 241
REVISION_HOURS_CHANGED = 176
DRAFT_DATE_CHANGED = 111
TEAM_DIVISION_CHANGED = 163

WIDE_RECEIVER = 3
RUNNING_BACK = 2
JETS = 20
FALCONS = 1


def message(
    message_id: str,
    message_type_id: int,
    *,
    target: int,
    to: int | str | None,
    source: int | str | None = None,
    at: int = HAPPENED_AT,
    author: str = MEMBER,
) -> dict[str, Any]:
    return {
        "id": message_id,
        "messageTypeId": message_type_id,
        "date": at,
        "author": author,
        "targetId": target,
        "from": source,
        "to": to,
    }


def topic(
    topic_id: str,
    *messages: dict[str, Any],
    at: int = HAPPENED_AT,
    kind: str = "ACTIVITY_TRANSACTIONS",
) -> dict[str, Any]:
    return {
        "id": topic_id,
        "type": kind,
        "date": at,
        "messages": list(messages),
    }


def feed(*topics: dict[str, Any]) -> dict[str, Any]:
    return {"topics": list(topics)}


def add_and_drop(
    topic_id: str, *, team: int, added: int, dropped: int, at: int = HAPPENED_AT
) -> dict[str, Any]:
    """A free-agent pickup as ESPN files it."""
    return topic(
        topic_id,
        message(f"{topic_id}-add", FREE_AGENT_ADD, target=added, to=team, at=at),
        message(f"{topic_id}-drop", FREE_AGENT_DROP, target=dropped, to=team, at=at),
        at=at,
    )


def player(
    player_id: int,
    name: str,
    *,
    position: int,
    pro_team: int,
    injury: str | None = None,
) -> dict[str, Any]:
    """A pool entry, with ESPN's `injuryStatus` left out where `injury` is
    nothing, as ESPN leaves it."""
    return {
        "id": player_id,
        "status": "ONTEAM",
        "onTeamId": 4,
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
            **({} if injury is None else {"injuryStatus": injury}),
        },
    }


def players(*entries: dict[str, Any]) -> dict[str, Any]:
    return {"players": list(entries)}


def pro_teams(*teams: tuple[int, str]) -> dict[str, Any]:
    return {
        "settings": {
            "proTeams": [
                {
                    "id": team_id,
                    "abbrev": abbrev,
                    "byeWeek": 9,
                    "proGamesByScoringPeriod": {},
                }
                for team_id, abbrev in teams
            ]
        }
    }


def team(team_id: int, name: str, *owners: str) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": name[:3].upper(),
        "name": name,
        "owners": list(owners),
        "playoffSeed": team_id,
        "divisionId": 0,
        "waiverRank": team_id,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 0,
                "losses": 0,
                "ties": 0,
                "pointsFor": 0.0,
                "pointsAgainst": 0.0,
                "gamesBack": 0.0,
                "streakType": "WIN",
                "streakLength": 1,
            },
        },
    }


def teams(*entries: dict[str, Any]) -> dict[str, Any]:
    return {"teams": list(entries)}


def record(
    record_id: str,
    stage: str,
    *,
    team: int,
    status: str | None = "CANCELED",
    member: str = RIVAL,
    related: str | None = None,
    moves: tuple[tuple[int, int, int], ...] = (),
    at: int = HAPPENED_AT,
    processed: int | None = None,
    actions: dict[str, str] | None = None,
    expires: int | None = None,
) -> dict[str, Any]:
    """A transaction record, each move a player, the team he leaves and the team
    he joins."""
    return {
        "id": record_id,
        "type": stage,
        "status": status,
        "executionType": "CANCEL" if status == "CANCELED" else "EXECUTE",
        "teamId": team,
        "memberId": member,
        "bidAmount": 0,
        "isLeagueManager": False,
        "scoringPeriodId": 3,
        "proposedDate": at,
        "processDate": processed,
        "expirationDate": expires,
        "relatedTransactionId": related,
        "teamActions": actions,
        "items": [
            {
                "playerId": player_id,
                "type": "TRADE",
                "fromTeamId": source,
                "toTeamId": destination,
                "fromLineupSlotId": 20,
                "toLineupSlotId": 20,
            }
            for player_id, source, destination in moves
        ],
    }
