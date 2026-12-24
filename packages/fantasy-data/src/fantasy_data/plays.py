"""Each NFL game's plays, from ESPN's play list on its core API, which needs no
login.

A play names every player in it by ESPN's id, which the fantasy game uses too,
with his role in it.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .transport import PageClient, SourceUnreadableError

CORE = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl"

PLAY_LISTS = "espn-plays"
"""The cache dataset these documents are held under."""

PAGE = 500
"""Plays asked for at once, well above the 227 the longest game of 2026's
first fourteen weeks listed."""

END_OF_GAME = "66"
"""The type of the entry that closes a game's list."""

_LEFT_OUT = frozenset(
    {
        "$ref",
        "id",
        "alternativeText",
        "shortText",
        "shortAlternativeText",
        "teamParticipants",
        "probability",
        "modified",
    }
)
"""Of a play's fields, its own link, the id it is kept under, the alternative
texts, the two sides, which the team in possession implies, the link to ESPN's
win probability, and `modified`, which ESPN stamps afresh on every play of a
game it republishes, changed or not."""

_UNREAD = frozenset(
    {
        "$ref",
        "abbreviation",
        "displayName",
        "displayValue",
        "downDistanceText",
        "shortDownDistanceText",
        "possessionText",
        "position",
        "statistics",
        "playStatistics",
    }
)
"""Within a field, the copies written for display, the links to resources
nothing reads, and the link to a player's own line, which `read_line` reads."""

_MARKS = ("fumble", "lateral", "muff")

CREDITED = frozenset(
    {
        "passer",
        "rusher",
        "receiver",
        "kicker",
        "returner",
        "scorer",
        "patScorer",
        "patPasser",
        "patRusher",
        "fumbler",
        "other",
    }
)
"""The roles a fantasy line can credit, `other` among them because ESPN gives
it to one of a lateral's two ball carriers."""


@dataclass(frozen=True, slots=True)
class Play:
    play_id: int
    fields: Mapping[str, Any]
    """What the list gives for the play, each link as the id it names, but for
    the fields left out."""

    lined: tuple[int, ...]
    """The players whose own line for the play is read with it: those in a
    credited role on a play where a fumble, a lateral, a muff, or a penalty
    that leaves the play standing can make the play's net yards differ from a
    player's. Elsewhere the roles and the net yards credit each player."""


@dataclass(frozen=True, slots=True)
class GamePlays:
    plays: tuple[Play, ...]
    ended: bool
    stamped: str
    """The latest time ESPN stamped a play in this copy of the list, to the
    minute, which an older copy served from a cache does not reach."""


def _linked(link: str) -> int:
    return int(link.split("?", 1)[0].rstrip("/").rsplit("/", 1)[1])


def kept_field(value: Any) -> Any:
    if isinstance(value, dict):
        if value.keys() == {"$ref"}:
            return _linked(value["$ref"])
        return {
            key: kept_field(item) for key, item in value.items() if key not in _UNREAD
        }
    if isinstance(value, list):
        return [kept_field(item) for item in value]
    return value


def _lined(item: Mapping[str, Any]) -> tuple[int, ...]:
    text = item.get("text", "").lower()
    if not (item.get("isPenalty") and "no play" not in text) and not any(
        mark in text for mark in _MARKS
    ):
        return ()
    return tuple(
        dict.fromkeys(
            _linked(participant["athlete"]["$ref"])
            for participant in item.get("participants", ())
            if participant["type"] in CREDITED and "playStatistics" in participant
        )
    )


def parse_plays(text: str) -> GamePlays:
    payload = json.loads(text)
    items = payload["items"]
    if payload["count"] != len(items):
        raise ValueError("the list runs past one page")
    return GamePlays(
        plays=tuple(
            Play(
                play_id=int(item["id"]),
                fields={
                    field: kept_field(value)
                    for field, value in item.items()
                    if field not in _LEFT_OUT
                },
                lined=_lined(item),
            )
            for item in items
        ),
        ended=any(item.get("type", {}).get("id") == END_OF_GAME for item in items),
        stamped=max((item.get("modified", "") for item in items), default=""),
    )


def parse_line(text: str) -> dict[str, dict[str, float]]:
    line: dict[str, dict[str, float]] = {}
    for category in json.loads(text)["splits"]["categories"]:
        credited = {
            stat["name"]: stat["value"] for stat in category["stats"] if stat["value"]
        }
        if credited:
            line[category["name"]] = credited
    return line


async def read_plays(client: PageClient, game_id: int) -> GamePlays:
    """Every play ESPN lists for the game so far, in its order, and whether
    the list has closed. The game's id is ESPN's event id, which the fantasy
    schedule gives it too."""
    page = await client.get_page(
        operation="read_plays",
        dataset=PLAY_LISTS,
        url=f"{CORE}/events/{game_id}/competitions/{game_id}/plays?limit={PAGE}",
        max_age=0.0,
    )
    try:
        return parse_plays(page.text)
    except (AttributeError, LookupError, TypeError, ValueError):
        raise SourceUnreadableError(
            "read_plays", "no whole play list in the answer"
        ) from None


async def read_line(
    client: PageClient, *, game_id: int, play_id: int, player_id: int
) -> dict[str, dict[str, float]]:
    """What ESPN credits the player with on the play, by category, leaving
    out each figure at zero."""
    page = await client.get_page(
        operation="read_line",
        dataset=PLAY_LISTS,
        url=(
            f"{CORE}/events/{game_id}/competitions/{game_id}/plays/{play_id}"
            f"/participants/{player_id}/statistics/0"
        ),
        max_age=0.0,
    )
    try:
        return parse_line(page.text)
    except (AttributeError, LookupError, TypeError, ValueError):
        raise SourceUnreadableError("read_line", "no line in the answer") from None
