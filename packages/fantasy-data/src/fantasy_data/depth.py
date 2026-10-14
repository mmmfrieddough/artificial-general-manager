"""A club's depth chart as ESPN lists it, at the positions a fantasy lineup
starts.

The order is the one ESPN publishes for the club. It says who is listed behind
whom, not who will get the snaps, and nothing here ranks or corrects it.
"""

import json
from dataclasses import dataclass
from typing import Any

from .transport import PageClient, SourceUnavailableError

DEPTH_CHARTS = "nfl-depth-charts"
"""The cache dataset a club's chart is held under."""

DEPTH_MAX_AGE = 3600.0
"""Seconds a retrieved chart is reused for. A club revises its listed order
around once a week, and a turn asking about a starter's injury asks again."""

_SLOTS = ("qb", "rb", "fb", "wr1", "wr2", "wr3", "te", "pk")
"""ESPN's keys for the slots a fantasy player can be listed at, in the order
they are reported. The offence and the special teams are separate charts, and
a club lists a fullback only where it uses one."""


@dataclass(frozen=True, slots=True)
class ListedPlayer:
    athlete_id: int
    """ESPN's player id, the same one the fantasy league uses."""
    name: str


@dataclass(frozen=True, slots=True)
class DepthSlot:
    slot: str
    """ESPN's slot name in capitals, such as `RB` or `WR2`."""
    players: tuple[ListedPlayer, ...]
    """Starter first."""


@dataclass(frozen=True, slots=True)
class DepthChart:
    club: str
    slots: tuple[DepthSlot, ...]
    age: float
    """Seconds since the provider served the chart."""


def _listed(athlete: Any) -> ListedPlayer | None:
    if not isinstance(athlete, dict):
        return None
    athlete_id, name = athlete.get("id"), athlete.get("displayName")
    if not isinstance(athlete_id, str) or not athlete_id.isdigit():
        return None
    if not isinstance(name, str):
        return None
    return ListedPlayer(athlete_id=int(athlete_id), name=name)


def parse_depth_chart(document: str) -> tuple[DepthSlot, ...]:
    """The fantasy slots a club's charts carried, starter first in each."""
    try:
        charts = json.loads(document).get("depthchart")
    except (ValueError, AttributeError):
        charts = None
    if not isinstance(charts, list):
        raise SourceUnavailableError(
            "read_depth_chart", "the provider's answer was not a depth chart"
        )
    positions: dict[str, Any] = {}
    for chart in charts:
        if isinstance(chart, dict) and isinstance(chart.get("positions"), dict):
            positions.update(chart["positions"])
    slots: list[DepthSlot] = []
    for key in _SLOTS:
        position = positions.get(key)
        athletes = position.get("athletes") if isinstance(position, dict) else None
        if not isinstance(athletes, list):
            continue
        listed = tuple(
            player for player in map(_listed, athletes) if player is not None
        )
        slots.append(DepthSlot(slot=key.upper(), players=listed))
    if not slots:
        raise SourceUnavailableError(
            "read_depth_chart", "the provider's chart listed no fantasy slot"
        )
    return tuple(slots)


async def read_depth_chart(
    client: PageClient, *, club: str, max_age: float = DEPTH_MAX_AGE
) -> DepthChart:
    """One club's listed depth. `club` is its NFL abbreviation as ESPN spells
    it, and the caller is what keeps it to letters."""
    page = await client.get_page(
        operation="read_depth_chart",
        dataset=DEPTH_CHARTS,
        url=(
            "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
            f"/teams/{club.lower()}/depthcharts"
        ),
        max_age=max_age,
    )
    return DepthChart(
        club=club.upper(), slots=parse_depth_chart(page.text), age=page.age
    )
