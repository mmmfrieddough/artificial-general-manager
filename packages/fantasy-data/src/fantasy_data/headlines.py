"""ESPN's general NFL headlines, in the order ESPN ranks them.

The feed is ESPN's own editorial ranking for a general NFL audience, so its
order is kept as served: it is neither sorted by time nor filtered for
relevance. Only items with nothing readable behind the headline are dropped.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .transport import PageClient, SourceUnavailableError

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
        and isinstance(item.get("headline"), str)
        and bool(item["headline"].strip())
        and item.get("type") != "Media"
        and item.get("premium") is not True
    )


def _published(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError:
        return None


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
            # Rendered unquoted, so anything but a bare code is not one.
            if (
                isinstance(abbreviation, str)
                and abbreviation.isalnum()
                and abbreviation not in clubs
            ):
                clubs.append(abbreviation)
        elif category.get("type") == "athlete":
            athlete_id, name = category.get("athleteId"), category.get("description")
            if isinstance(athlete_id, int) and isinstance(name, str):
                athletes.append(TaggedAthlete(athlete_id=athlete_id, name=name))
    description = item.get("description")
    return Headline(
        headline=item["headline"],
        description=description if isinstance(description, str) else None,
        published_at=_published(item.get("published")),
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
        raise SourceUnavailableError(
            "read_headlines", "the provider's answer was not the headline feed"
        )
    return tuple(_headline(item) for item in items if _readable(item))[:TOP_HEADLINES]


async def read_headlines(
    client: PageClient, *, max_age: float = HEADLINES_MAX_AGE
) -> Headlines:
    """ESPN's current top NFL headlines."""
    page = await client.get_page(
        operation="read_headlines", dataset=HEADLINES, url=_URL, max_age=max_age
    )
    return Headlines(items=parse_headlines(page.text), age=page.age)
