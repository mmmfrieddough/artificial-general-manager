"""Where each NFL game stands, from ESPN's live games feed on its Site host."""

from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx

from .nfl_games import NflGame
from .transport import EspnUnavailableError, EspnUnreadableError

GAMES_FEED = "https://site.api.espn.com/apis/fantasy/v2/games/ffl/games"
GAME_STAGES = "game_stages"
GAMES_PLAYED = "games_played"

FEED_DATES = ZoneInfo("America/New_York")
"""The zone the feed files a game's date in."""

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


def parse_games_played(payload: Any) -> dict[int, float]:
    """How much of each game has been played, from 0 to 1, by its ESPN event
    id. A game in a stage outside the three is left out."""
    played: dict[int, float] = {}
    for event in payload["events"]:
        stage = event["status"]
        if stage == "pre":
            played[int(event["id"])] = 0.0
        elif stage == "post":
            played[int(event["id"])] = 1.0
        elif stage == "in":
            played[int(event["id"])] = float(event["percentComplete"]) / 100.0
    return played


async def _feed[T](
    client: httpx.AsyncClient,
    operation: str,
    parse: Callable[[Any], T],
    *,
    first: date,
    last: date,
) -> T:
    try:
        response = await client.get(
            GAMES_FEED,
            params={"dates": f"{first:%Y%m%d}-{last:%Y%m%d}", "pbpOnly": "true"},
        )
    except httpx.HTTPError as failure:
        raise EspnUnavailableError(operation, type(failure).__name__) from failure
    if response.status_code != 200:
        raise EspnUnavailableError(
            operation, f"status {response.status_code}", response.status_code
        )
    try:
        return parse(response.json())
    except (KeyError, TypeError, ValueError) as failure:
        raise EspnUnreadableError(operation, f"unusable body: {failure}") from failure


async def read_game_stages(
    client: httpx.AsyncClient, *, first: date, last: date
) -> Mapping[int, GameStage]:
    """The stage of every game played from `first` to `last`, US Eastern
    dates, as the feed files them. A game listed on neither day is absent."""
    return await _feed(client, GAME_STAGES, parse_game_stages, first=first, last=last)


async def read_games_played(
    client: httpx.AsyncClient, games: Iterable[NflGame], *, now: datetime
) -> Mapping[int, float]:
    """How much of each of these games has been played, from 0 to 1, by game id.

    A game not yet kicked off is unplayed without asking the feed, so a week
    nobody has started reads nothing. A game the feed does not list, such as
    a postponement, is absent.
    """
    played: dict[int, float] = {}
    started: list[NflGame] = []
    for game in games:
        if game.kickoff is None or game.kickoff > now:
            played[game.game_id] = 0.0
        else:
            started.append(game)
    if not started:
        return played
    dates = [
        game.kickoff.astimezone(FEED_DATES).date()
        for game in started
        if game.kickoff is not None
    ]
    feed = await _feed(
        client, GAMES_PLAYED, parse_games_played, first=min(dates), last=max(dates)
    )
    played.update(
        (game.game_id, feed[game.game_id]) for game in started if game.game_id in feed
    )
    return played
