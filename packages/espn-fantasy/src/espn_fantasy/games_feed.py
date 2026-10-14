"""Where each NFL game stands, from ESPN's live games feed on its Site host."""

from collections.abc import Mapping
from datetime import date
from typing import Any, Literal

import httpx

from .transport import EspnUnavailableError, EspnUnreadableError

GAMES_FEED = "https://site.api.espn.com/apis/fantasy/v2/games/ffl/games"
GAME_STAGES = "game_stages"

type GameStage = Literal["pre", "in", "post"]


def open_site_client() -> httpx.AsyncClient:
    """A client for the Site host. It refuses the browser `User-Agent` the
    league reads send through this library, and serves the library's own, so
    this sends that, and no credentials, which the host does not need."""
    return httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0))


def parse_game_stages(payload: Any) -> dict[int, GameStage]:
    """Each game's stage by its ESPN event id, which is the id the fantasy
    schedule gives the same game. A game in a stage outside the three, such as
    a postponement, is left out."""
    stages: dict[int, GameStage] = {}
    for event in payload["events"]:
        stage = event["status"]
        if stage == "pre" or stage == "in" or stage == "post":
            stages[int(event["id"])] = stage
    return stages


async def read_game_stages(
    client: httpx.AsyncClient, *, first: date, last: date
) -> Mapping[int, GameStage]:
    """The stage of every game played from `first` to `last`, US Eastern
    dates, as the feed files them. A game listed on neither day is absent."""
    try:
        response = await client.get(
            GAMES_FEED,
            params={"dates": f"{first:%Y%m%d}-{last:%Y%m%d}", "pbpOnly": "true"},
        )
    except httpx.HTTPError as failure:
        raise EspnUnavailableError(GAME_STAGES, type(failure).__name__) from failure
    if response.status_code != 200:
        raise EspnUnavailableError(
            GAME_STAGES, f"status {response.status_code}", response.status_code
        )
    try:
        return parse_game_stages(response.json())
    except (KeyError, TypeError, ValueError) as failure:
        raise EspnUnreadableError(GAME_STAGES, f"unusable body: {failure}") from failure
