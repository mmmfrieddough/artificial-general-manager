"""Headline feed bodies trimmed from ESPN's NFL news feed of October 4, 2026."""

import json
import zlib
from typing import Any


def club(team_id: int, abbreviation: str) -> dict[str, Any]:
    return {
        "type": "team",
        "teamId": team_id,
        "description": abbreviation,
        "team": {"id": team_id, "abbreviation": abbreviation},
    }


def athlete(athlete_id: int, name: str) -> dict[str, Any]:
    return {"type": "athlete", "athleteId": athlete_id, "description": name}


def item(
    headline: str,
    *categories: dict[str, Any],
    published: str = "2026-10-04T15:29:14Z",
    description: str | None = None,
    kind: str = "HeadlineNews",
    premium: bool = False,
) -> dict[str, Any]:
    return {
        "id": zlib.crc32(headline.encode()),
        "type": kind,
        "headline": headline,
        "description": description,
        "published": published,
        "premium": premium,
        "categories": [{"type": "league", "description": "NFL"}, *categories],
        "story": "<p>The article itself, which nothing here keeps.</p>",
    }


def feed(*items: dict[str, Any]) -> str:
    return json.dumps(
        {
            "resultsCount": len(items),
            "resultsLimit": 50,
            "resultsOffset": 0,
            "headlines": list(items),
            "status": "success",
        }
    )


MARIOTA = item(
    "Marcus Mariota out as Commanders turn to rookie Athan Kaliakmanis",
    club(11, "IND"),
    club(28, "WSH"),
    athlete(2576980, "Marcus Mariota"),
    athlete(4432722, "Athan Kaliakmanis"),
    description=(
        "Marcus Mariota left Sunday's game against the Colts with a knee injury,"
        " forcing the Commanders to turn to seventh-round rookie Athan"
        " Kaliakmanis at quarterback."
    ),
)

SCHOTTENHEIMER = item(
    "Brian Schottenheimer owned up to Rio mistakes in Cowboys meeting",
    club(6, "DAL"),
    published="2026-10-04T12:50:51Z",
)

HARMON = item(
    "Source: Steelers' Derrick Harmon expected to miss multiple weeks",
    club(23, "PIT"),
    athlete(4682980, "Derrick Harmon"),
    published="2026-10-04T14:56:58Z",
)
