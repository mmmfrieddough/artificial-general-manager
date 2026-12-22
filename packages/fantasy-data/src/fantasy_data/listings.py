"""ESPN's NFL injury listings: every player ESPN lists, with the injury itself,
an estimated return, and ESPN's note."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from .inactives import _timestamp
from .transport import SITE, PageClient, SourceUnreadableError

INJURY_LISTINGS = "nfl-injury-listings"
"""The cache dataset the feed is held under."""

_ATHLETE = re.compile(r"/id/(\d+)")
"""ESPN's player id in a link's address. The feed's athlete has no id field, so
his links are the only place it is given."""


@dataclass(frozen=True, slots=True)
class InjuryListing:
    """One player as ESPN lists him. A healthy player ESPN has only written a
    note about is listed too, as Active with no injury."""

    athlete_id: int
    """ESPN's player id, the same one the fantasy league uses."""
    entry_id: str | None
    """ESPN's id for this entry, which a new injury changes and a new note on
    the same one does not."""
    name: str
    club: str | None
    """His club's abbreviation as ESPN spells it."""
    position: str | None
    status: str
    """ESPN's status in its own words, such as Questionable or Injured
    Reserve."""
    fantasy_status: str | None
    """ESPN's finer status, which tells a reserve list from a week's Out and a
    player designated to return from one who is not: OUT, INACTIVE, IR, IR-R,
    PUP-R."""
    updated_at: datetime | None
    injury: str | None
    """The injury as ESPN types it, such as Hamstring, Concussion or Illness. It
    is not always why he missed a practice: the note gives that, where ESPN
    says."""
    location: str | None
    detail: str | None
    """What kind, such as Sprain, Surgery or Fracture, where ESPN says."""
    side: str | None
    return_date: date | None
    """ESPN's estimate of his return. For a player in doubt for his next game it
    is that game's day."""
    note: str | None
    long_note: str | None


@dataclass(frozen=True, slots=True)
class InjuryListings:
    season: int
    items: tuple[InjuryListing, ...]
    """One per player: where ESPN lists him twice, the entry it wrote last."""
    passed_over: int
    """Entries and clubs that could not be read. With any, a player missing
    from `items` may only have been unreadable."""


def _slim(part: dict[str, Any]) -> dict[str, Any]:
    """A part of the feed cut to what is read from it, as it is parsed: each
    athlete carries his whole club and a dozen links, most of the nine megabytes
    a feed runs to."""
    if "logos" in part and "abbreviation" in part:
        return {"abbreviation": part["abbreviation"]}
    if "href" in part:
        return {"href": part["href"]}
    return part


def _text(value: Any) -> str | None:
    """A field's text, where ESPN gave any: it writes `Not Specified` for a
    detail or a side it does not know."""
    if not isinstance(value, str) or not value.strip() or value == "Not Specified":
        return None
    return value.strip()


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _listing(entry: Any) -> InjuryListing | None:
    athlete = entry.get("athlete") if isinstance(entry, dict) else None
    if not isinstance(athlete, dict):
        return None
    links = athlete.get("links")
    found = next(
        (
            match
            for link in (links if isinstance(links, list) else ())
            if isinstance(link, dict)
            and isinstance(link.get("href"), str)
            and (match := _ATHLETE.search(link["href"]))
        ),
        None,
    )
    name, status = athlete.get("displayName"), entry.get("status")
    if found is None or not isinstance(name, str) or not isinstance(status, str):
        return None
    team, position = athlete.get("team"), athlete.get("position")
    details = entry.get("details")
    details = details if isinstance(details, dict) else {}
    finer = details.get("fantasyStatus")
    updated, entry_id = entry.get("date"), entry.get("id")
    return InjuryListing(
        athlete_id=int(found.group(1)),
        entry_id=entry_id if isinstance(entry_id, str) else None,
        name=name,
        club=_text(team.get("abbreviation")) if isinstance(team, dict) else None,
        position=(
            _text(position.get("abbreviation")) if isinstance(position, dict) else None
        ),
        status=status,
        fantasy_status=(
            _text(finer.get("abbreviation")) if isinstance(finer, dict) else None
        ),
        updated_at=_timestamp(updated) if isinstance(updated, str) else None,
        injury=_text(details.get("type")),
        location=_text(details.get("location")),
        detail=_text(details.get("detail")),
        side=_text(details.get("side")),
        return_date=_day(details.get("returnDate")),
        note=_text(entry.get("shortComment")),
        long_note=_text(entry.get("longComment")),
    )


def parse_injury_listings(document: str) -> InjuryListings:
    """The season a feed is for and every player it lists. An entry that does
    not say who it is about, or a club whose entries are not a list, is counted
    as passed over."""
    try:
        body = json.loads(document, object_hook=_slim)
        season = body["season"]["year"]
        clubs = body["injuries"]
    except (ValueError, KeyError, TypeError):
        season = clubs = None
    if not isinstance(season, int) or not isinstance(clubs, list):
        raise SourceUnreadableError(
            "read_injury_listings", "the provider's answer was not the injury feed"
        )
    latest: dict[int, InjuryListing] = {}
    passed_over = 0
    for club in clubs:
        entries = club.get("injuries") if isinstance(club, dict) else None
        if not isinstance(entries, list):
            passed_over += 1
            continue
        for entry in entries:
            listing = _listing(entry)
            if listing is None:
                passed_over += 1
                continue
            kept = latest.get(listing.athlete_id)
            if kept is None or (
                listing.updated_at is not None
                and (kept.updated_at is None or listing.updated_at > kept.updated_at)
            ):
                latest[listing.athlete_id] = listing
    if not latest:
        # ESPN notes hundreds of healthy players all season, so a feed listing
        # nobody is an answer gone wrong and not a league with no one hurt.
        raise SourceUnreadableError(
            "read_injury_listings", "the injury feed listed nobody"
        )
    return InjuryListings(
        season=season, items=tuple(latest.values()), passed_over=passed_over
    )


async def read_injury_listings(client: PageClient) -> InjuryListings:
    """Every player ESPN lists now, asked of ESPN on every call."""
    page = await client.get_page(
        operation="read_injury_listings",
        dataset=INJURY_LISTINGS,
        url=f"{SITE}/injuries",
        max_age=0.0,
    )
    return parse_injury_listings(page.text)
