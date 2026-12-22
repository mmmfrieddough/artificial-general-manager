"""ESPN's top NFL headlines, in the order ESPN ranks them.

That order is an editorial ranking for a general NFL audience, so it is kept as
served rather than sorted by time or filtered for fantasy relevance.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .inactives import _timestamp
from .transport import PageClient, SourceUnreadableError

HEADLINES = "nfl-headlines"
"""The cache dataset the feed is held under."""

_URL = "https://now.core.api.espn.com/v1/sports/football/nfl/news?limit=50"
"""The NFL-only address at the server's own cap. Unasked, it serves ten, and
ten served leaves fewer than ten once video and paywalled items are dropped."""

TOP_HEADLINES = 10
"""How many headlines are kept."""

HEADLINES_MAX_AGE = 900.0
"""Seconds a retrieved feed is reused for. A headline here is prominence rather
than an alert, and the body at the server's cap runs to about a megabyte."""


@dataclass(frozen=True, slots=True)
class TaggedAthlete:
    athlete_id: int
    """ESPN's player id, the same one the fantasy league uses."""
    name: str


@dataclass(frozen=True, slots=True)
class Headline:
    headline_id: int
    """ESPN's id for the story, which an edited headline keeps."""
    headline: str
    description: str | None
    published_at: datetime | None
    clubs: tuple[str, ...]
    """NFL abbreviations as ESPN spells them, for every club ESPN tagged."""
    athletes: tuple[TaggedAthlete, ...]


@dataclass(frozen=True, slots=True)
class Headlines:
    items: tuple[Headline, ...]
    age: float
    """Seconds since the provider served the feed these were read from."""


def _readable(item: Any) -> bool:
    return (
        isinstance(item, dict)
        and isinstance(item.get("id"), int)
        and isinstance(item.get("headline"), str)
        and bool(item["headline"].strip())
        and item.get("type") != "Media"
        and item.get("premium") is not True
    )


def _headline(item: dict[str, Any]) -> Headline:
    clubs: list[str] = []
    athletes: list[TaggedAthlete] = []
    categories = item.get("categories")
    for category in categories if isinstance(categories, list) else ():
        if not isinstance(category, dict):
            continue
        team = category.get("team")
        if category.get("type") == "team" and isinstance(team, dict):
            abbreviation = team.get("abbreviation")
            if isinstance(abbreviation, str) and abbreviation not in clubs:
                clubs.append(abbreviation)
        elif category.get("type") == "athlete":
            athlete_id, name = category.get("athleteId"), category.get("description")
            if isinstance(athlete_id, int) and isinstance(name, str):
                athletes.append(TaggedAthlete(athlete_id=athlete_id, name=name))
    description, published = item.get("description"), item.get("published")
    return Headline(
        headline_id=item["id"],
        headline=item["headline"],
        description=description if isinstance(description, str) else None,
        published_at=_timestamp(published) if isinstance(published, str) else None,
        clubs=tuple(clubs),
        athletes=tuple(athletes),
    )


def parse_headlines(document: str) -> tuple[Headline, ...]:
    """The top headlines a feed carried, in the order it carried them."""
    try:
        items = json.loads(document).get("headlines")
    except (ValueError, AttributeError):
        items = None
    if not isinstance(items, list):
        raise SourceUnreadableError(
            "read_headlines", "the provider's answer was not the headline feed"
        )
    return tuple(_headline(item) for item in items if _readable(item))[:TOP_HEADLINES]


def headline_record(item: Headline) -> dict[str, Any]:
    """The headline as JSON can hold it, without its id, which is the key to keep
    it under."""
    return {
        "headline": item.headline,
        "description": item.description,
        "published_at": item.published_at and item.published_at.isoformat(),
        "clubs": item.clubs,
        "athletes": [[tagged.athlete_id, tagged.name] for tagged in item.athletes],
    }


def recorded_headline(headline_id: int, record: Mapping[str, Any]) -> Headline:
    """The headline a `headline_record` was made from."""
    published = record["published_at"]
    return Headline(
        headline_id=headline_id,
        headline=record["headline"],
        description=record["description"],
        published_at=published and datetime.fromisoformat(published),
        clubs=tuple(record["clubs"]),
        athletes=tuple(TaggedAthlete(*tagged) for tagged in record["athletes"]),
    )


async def read_headlines(
    client: PageClient, *, max_age: float = HEADLINES_MAX_AGE
) -> Headlines:
    """ESPN's current top NFL headlines."""
    page = await client.get_page(
        operation="read_headlines", dataset=HEADLINES, url=_URL, max_age=max_age
    )
    return Headlines(items=parse_headlines(page.text), age=page.age)
