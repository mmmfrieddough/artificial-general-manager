"""Depth chart and transaction bodies in the shape ESPN's Site host served on
October 14, 2026, trimmed to what the readers look at."""

import json
from typing import Any


def athlete(athlete_id: int, name: str) -> dict[str, Any]:
    return {
        "id": str(athlete_id),
        "displayName": name,
        "injuries": [],
        "links": [{"href": "https://www.espn.com/nfl/player/_/id/0/x"}],
    }


def slot(abbreviation: str, *athletes: dict[str, Any]) -> dict[str, Any]:
    return {
        "position": {"abbreviation": abbreviation, "displayName": abbreviation},
        "athletes": list(athletes),
    }


def depth_chart(*charts: tuple[str, dict[str, dict[str, Any]]]) -> str:
    return json.dumps(
        {
            "status": "success",
            "team": {"id": "21", "abbreviation": "PHI"},
            "depthchart": [
                {"id": str(number), "name": name, "positions": positions}
                for number, (name, positions) in enumerate(charts)
            ],
        }
    )


EAGLES_DEFENSE = ("Base 3-4 D", {"lde": slot("LDE", athlete(4685759, "Jalen Carter"))})
EAGLES_SPECIAL_TEAMS = (
    "Special Teams",
    {
        "pk": slot("PK", athlete(3050478, "Jake Elliott")),
        "kr": slot("KR", athlete(3926231, "Britain Covey")),
    },
)
EAGLES_OFFENSE = (
    "3WR 1TE",
    {
        "wr1": slot(
            "WR",
            athlete(4241478, "DeVonta Smith"),
            athlete(4241372, "Hollywood Brown"),
        ),
        "lt": slot("LT", athlete(4040980, "Jordan Mailata")),
        "qb": slot(
            "QB", athlete(4040715, "Jalen Hurts"), athlete(4685201, "Tanner McKee")
        ),
        "rb": slot(
            "RB",
            athlete(3929630, "Saquon Barkley"),
            athlete(4431545, "Will Shipley"),
            athlete(4360238, "Dameon Pierce"),
        ),
        "te": slot("TE", athlete(3121023, "Dallas Goedert")),
    },
)


def transaction(day: str, club_id: int, club: str, description: str) -> dict[str, Any]:
    return {
        "date": f"{day}T07:00Z",
        "description": description,
        "team": {
            "id": str(club_id),
            "abbreviation": club,
            "displayName": club,
            "logos": [{"href": "https://a.espncdn.com/i/teamlogos/nfl/500/x.png"}],
        },
    }


def transactions(*entries: dict[str, Any]) -> str:
    return json.dumps(
        {
            "status": "success",
            "count": 1827,
            "pageSize": 150,
            "transactions": list(entries),
        }
    )


BROWNS = transaction(
    "2026-10-13",
    5,
    "CLE",
    "Signed RB Audric Estime to the active roster. Placed RB Raheim Sanders on"
    " injured reserve. Signed TE Devin Culp and G Vershon Lee to the practice"
    " squad.",
)
CHIEFS = transaction(
    "2026-10-13",
    12,
    "KC",
    "Signed WR Justin Watson to the practice squad. Placed WR Tyquan Thornton on"
    " injured reserve. Signed LB Cam Jones to the active roster.",
)
EAGLES = transaction(
    "2026-10-07",
    21,
    "PHI",
    "Traded G Cam Jurgens and a conditional 2027 seventh-round pick to Baltimore"
    " in exchange for a 2027 fifth-round pick and a 2028 second-round pick."
    " Signed RB Dameon Pierce from the practice squad.",
)
CARDINALS = transaction(
    "2026-10-06",
    22,
    "ARI",
    "Traded WR Marvin Harrison Jr. and a 2027 sixth-round draft pick to Houston"
    " for 2027 second- and seventh-round draft picks.",
)
