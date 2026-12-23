"""ESPN's injury listings feed, hand-written from a real one.

Reduced to the fields the reader keeps: the athlete's links, which carry his
id, his name, club and position, and the entry's status, date, notes and
details.
"""

import json
from typing import Any

SEASON = 2026


def entry(
    athlete_id: int,
    name: str,
    status: str,
    *,
    position: str = "WR",
    date: str = "2026-12-17T21:13Z",
    note: str | None = None,
    finer: str | None = None,
    **details: str,
) -> dict[str, Any]:
    """One player's entry. An Active one carries a note and no details."""
    slug = name.lower().replace(" ", "-")
    status_too = {"fantasyStatus": {"abbreviation": finer}}
    return {
        "id": str(600_000 + athlete_id),
        "status": status,
        "date": date,
        "shortComment": note,
        "longComment": note and f"{note} More on that.",
        "athlete": {
            "displayName": name,
            "links": [
                {"href": f"https://www.espn.com/nfl/player/_/id/{athlete_id}/{slug}"}
            ],
            "position": {"abbreviation": position},
            "team": {"abbreviation": "CIN"},
        },
        **({"details": details | (status_too if finer else {})} if details else {}),
    }


def feed(*entries: dict[str, Any], season: int = SEASON) -> dict[str, Any]:
    """The feed with every entry under one club's heading, which the reader
    does not read: each entry names its own club."""
    return {
        "season": {"year": season},
        "injuries": [{"displayName": "A Club", "injuries": list(entries)}],
    }


def body(*entries: dict[str, Any]) -> str:
    return json.dumps(feed(*entries))


HAMSTRING = entry(
    4040715,
    "Hurt Receiver",
    "Questionable",
    finer="QUESTIONABLE",
    note="Receiver (hamstring) was limited in Thursday's practice.",
    type="Hamstring",
    location="Leg",
    detail="Strain",
    side="Not Specified",
    returnDate="2026-12-20",
)
NOTED = entry(
    3915511,
    "Fine Passer",
    "Active",
    position="QB",
    note="Passer (ribs) has no designation for Sunday's game.",
)
