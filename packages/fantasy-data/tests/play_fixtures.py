"""ESPN's play list and a player's line for a play, hand-written from a real
game's, with every field a play carries and the links it carries in their
place."""

from typing import Any

CORE = "http://sports.core.api.espn.com/v2/sports/football/leagues/nfl"
GAME = 401873109
MINNESOTA = 16
COUSINS = 14880
DALLAS = 4240631
DAVIS = 3916923


def _link(path: str) -> dict[str, str]:
    return {"$ref": f"{CORE}/{path}?lang=en&region=us"}


def _spot(down: int, distance: int, yard_line: int, team: int) -> dict[str, Any]:
    return {
        "down": down,
        "distance": distance,
        "yardLine": yard_line,
        "yardsToEndzone": yard_line,
        "downDistanceText": f"{down} & {distance}",
        "shortDownDistanceText": f"{down} & {distance}",
        "possessionText": f"MIN {100 - yard_line}",
        "team": _link(f"seasons/2026/teams/{team}"),
    }


def play(
    play_id: int,
    *players: tuple[int, str],
    text: str = (
        "(Shotgun) K.Cousins pass short right to D.Dallas pushed ob at MIN 37"
        " for 12 yards (C.Davis)."
    ),
    kind: tuple[str, str] = ("24", "Pass Reception"),
    penalty: bool = False,
    yards: int = 12,
    linked: bool = True,
    modified: str = "2026-12-11T04:32Z",
) -> dict[str, Any]:
    """A play as the list gives it, naming each player with his role, each
    with a link to his own line unless `linked` is false."""
    base = f"events/{GAME}/competitions/{GAME}/plays/{play_id}"
    participants = []
    for order, (player, role) in enumerate(players, start=1):
        participant: dict[str, Any] = {
            "athlete": _link(f"seasons/2026/athletes/{player}"),
            "position": _link("positions/8"),
            "order": order,
            "type": role,
        }
        if linked:
            participant["statistics"] = _link(
                f"{base}/participants/{player}/statistics/1"
            )
            participant["playStatistics"] = _link(
                f"{base}/participants/{player}/statistics/0"
            )
        participants.append(participant)
    item: dict[str, Any] = {
        **_link(base),
        "id": str(play_id),
        "sequenceNumber": str(play_id % 100_000),
        "type": {"id": kind[0], "text": kind[1], "abbreviation": "REC"},
        "text": text,
        "shortText": "Kirk Cousins Pass Complete for 12 Yds to DeeJay Dallas",
        "alternativeText": text,
        "shortAlternativeText": "Kirk Cousins Pass Complete",
        "awayScore": 0,
        "homeScore": 0,
        "period": {"number": 1},
        "clock": {"value": 849.0, "displayValue": "14:09"},
        "scoringPlay": False,
        "priority": False,
        "scoreValue": 0,
        "modified": modified,
        "team": _link(f"seasons/2026/teams/{MINNESOTA}"),
        "probability": _link(f"events/{GAME}/competitions/{GAME}/probabilities/1"),
        "wallclock": "2026-12-11T01:18:22Z",
        "teamParticipants": [
            {"team": _link(f"seasons/2026/teams/{MINNESOTA}"), "id": "16"}
        ],
        "isPenalty": penalty,
        "statYardage": yards,
        "drive": _link(f"events/{GAME}/competitions/{GAME}/drives/4018731091"),
        "start": _spot(3, 10, 75, MINNESOTA),
        "end": _spot(1, 10, 63, MINNESOTA),
        "yardsAfterCatch": 6,
        "isTurnover": False,
    }
    if participants:
        item["participants"] = participants
    if penalty:
        item["penalty"] = {
            "yards": 10,
            "type": {"slug": "unnecessary-roughness", "text": "Unnecessary Roughness"},
            "status": {"slug": "accepted", "text": "Accepted"},
        }
    return item


def catch(play_id: int, **changes: Any) -> dict[str, Any]:
    """A completed pass, Cousins to Dallas, with Davis making the tackle."""
    return play(
        play_id,
        (COUSINS, "passer"),
        (DALLAS, "receiver"),
        (DAVIS, "tackler"),
        **changes,
    )


def roughed(play_id: int, **changes: Any) -> dict[str, Any]:
    """A completed pass with a penalty that stands on top of it."""
    return catch(
        play_id,
        **{
            "penalty": True,
            "text": (
                "(Shotgun) K.Cousins pass short right to D.Dallas to MIN 37 for 12"
                " yards (C.Davis). PENALTY on NE-C.Davis, Unnecessary Roughness, 10"
                " yards, enforced at MIN 37."
            ),
            **changes,
        },
    )


def end_of_game(play_id: int) -> dict[str, Any]:
    return play(play_id, text="END GAME", kind=("66", "End of Game"), yards=0)


def plays(*items: dict[str, Any], count: int | None = None) -> dict[str, Any]:
    return {
        "$ref": f"{CORE}/events/{GAME}/competitions/{GAME}/plays",
        "count": len(items) if count is None else count,
        "pageIndex": 1,
        "pageSize": 500,
        "pageCount": 1,
        "items": list(items),
    }


def line(**categories: dict[str, float]) -> dict[str, Any]:
    """A player's line for a play: every figure ESPN tracks, most at zero, each
    under its category, with the ones given set."""
    return {
        "$ref": f"{CORE}/events/{GAME}/statistics/0",
        "play": _link(f"events/{GAME}/competitions/{GAME}/plays/1"),
        "splits": {
            "id": "0",
            "name": "play",
            "categories": [
                {
                    "name": name,
                    "displayName": name.title(),
                    "stats": [
                        {"name": "fumbles", "displayName": "Fumbles", "value": 0.0},
                        *(
                            {"name": stat, "displayName": stat, "value": value}
                            for stat, value in figures.items()
                        ),
                    ],
                }
                for name, figures in {"general": {}, **categories}.items()
            ],
        },
    }
