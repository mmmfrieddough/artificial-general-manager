"""The week's games as ESPN pushes them, hand-written from a real document's,
with a play spelled there from the same play as its game's list gives it."""

import copy
from typing import Any

import play_fixtures

HOME, AWAY = 16, 17


def pushed(play: dict[str, Any]) -> dict[str, Any]:
    """The copy of a listed play a push carries, with the fantasy game's team
    quarterback beside the passer."""

    def spot(listed: dict[str, Any]) -> dict[str, Any]:
        return {**listed, "team": _linked(listed["team"])}

    players: list[dict[str, Any]] = []
    for one in play.get("participants", ()):
        player = {"order": one["order"], "type": one["type"], "proTeamId": str(HOME)}
        if one["type"] == "passer":
            team = {"playerId": -15016, "order": 0, "type": "teamQuarterback"}
            players.insert(0, {**player, **team})
        players.append({**player, "playerId": _linked(one["athlete"])})
    return {
        "playId": play["id"],
        "playType": play["type"],
        "players": players,
        "period": play["period"]["number"],
        "clock": play["clock"]["value"],
        "start": spot(play["start"]),
        "end": spot(play["end"]),
        **{
            name: play[name]
            for name in (
                "sequenceNumber",
                "text",
                "shortText",
                "awayScore",
                "homeScore",
                "scoringPlay",
                "wallclock",
                "statYardage",
            )
        },
    }


def _linked(link: dict[str, str]) -> str:
    return link["$ref"].split("?")[0].rsplit("/", 1)[1]


def event(
    game_id: int,
    *plays: dict[str, Any],
    status: str = "in",
    clock: str = "14:09",
    played: float = 5.0,
) -> dict[str, Any]:
    """A game whose latest drive holds `plays`, as its list gives them."""
    items = [pushed(play) for play in plays]
    started = status != "pre"
    return {
        "id": str(game_id),
        "status": status,
        "fullStatus": {"type": {"name": f"STATUS_{status.upper()}", "state": status}},
        "period": 1 if started else 0,
        "clock": clock,
        "percentComplete": played,
        "competitors": [
            {"id": str(HOME), "homeAway": "home", "score": 0.0 if started else ""},
            {"id": str(AWAY), "homeAway": "away", "score": 0.0 if started else ""},
        ],
        "drive": {"id": _linked(plays[0]["drive"]), "teamId": str(HOME), "plays": items}
        if items
        else None,
        "lastPlay": copy.deepcopy(items[-1]) if items else {},
        "scoringPlays": [],
    }


def stats(game_id: int, player_id: int, **line: float) -> dict[str, Any]:
    return {
        str(player_id): {
            "id": player_id,
            "gameId": str(game_id),
            "proTeamId": str(HOME),
            "stats": {stat.removeprefix("s"): value for stat, value in line.items()},
        }
    }


def document(*events: dict[str, Any], **lines: Any) -> dict[str, Any]:
    return {"events": list(events), "statistics": lines}


def catch(game_id: int, number: int, **changes: Any) -> dict[str, Any]:
    """A completed pass, under an id that begins with its game's."""
    return play_fixtures.catch(int(f"{game_id}{number}"), **changes)
