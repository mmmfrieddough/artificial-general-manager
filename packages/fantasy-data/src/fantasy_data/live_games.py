"""Every NFL game of the week as it is played, from the websocket ESPN pushes its
FantasyCast page's data over, which needs no login.

A subscriber is given the address of a whole document, then changes to it as
JSON Patch operations. Every few changes ESPN saves the document as it then
stands and says so, which is how a copy gone wrong is put right without leaving
the connection.
"""

import asyncio
import base64
import json
import logging
import re
import time
import zlib
from collections.abc import AsyncGenerator, Callable, Iterator, Mapping
from contextlib import AbstractAsyncContextManager
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from jsonpatch import JsonPatchException, apply_patch
from jsonpointer import JsonPointerException
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from .plays import kept_field
from .transport import (
    PageClient,
    SourceUnavailableError,
    SourceUnreachableError,
    SourceUnreadableError,
)

FASTCAST = "https://fastcast.semfs.engsvc.go.com/public/websockethost"
"""What hands out the address and token of a connection."""

TOPIC = "scoreboard-ffl-fantasycast"

LIVE_GAMES = "espn-live-games"
"""The cache dataset these documents are held under."""

SILENCE = 45.0
"""Seconds without a frame a connection is given up after. ESPN sends a
heartbeat every ten or twenty."""

RENEW = 86400.0
"""Seconds a connection is kept, and past them until no game is under way. Ending
it lets what was read as it began be read afresh."""

DOUBTED = 60.0
"""Seconds a connection is kept without a document to trust. ESPN saves one after
three changes at most, which can take minutes when little happens, while a new
connection is given the last saved at once."""

SET_BACK = 1.0
"""How far, in percent of a game, a correction can put its clock back."""

_OPERATION = "follow_games"

_logger = logging.getLogger(__name__)

_FIELD = re.compile(r"/events/(\d+)/(\w+)")
_PROGRESS = frozenset({"clock", "period", "percentComplete"})

_COPIED = (
    "sequenceNumber",
    "text",
    "awayScore",
    "homeScore",
    "scoringPlay",
    "wallclock",
    "statYardage",
    "start",
    "end",
)
"""The fields the pushed copy of a play spells as the game's play list does."""


class _Misplaced(Exception):
    """A change meant for one game landed on another. ESPN names a game by its
    place among the week's, which changes when it reorders them."""


@dataclass(frozen=True, slots=True)
class LiveGame:
    under_way: bool
    state: Mapping[str, Any]
    """Where the game stands, under ESPN's own names."""

    plays: Mapping[int, Mapping[str, Any]]
    """The plays the document carries, which are the latest drive's and those
    that scored, each with what the push gives of the fields the game's play
    list has."""

    descriptions: Mapping[tuple[str, int], str]
    """Each copy's text by source and play id, before copies are combined."""

    injuries: Mapping[int, Mapping[str, Any]]
    """The injury reports on the players' lines, by player id."""


@dataclass(frozen=True, slots=True)
class LiveGames:
    message: int
    """The last message this document includes, zero for an unnumbered copy."""

    sent_at: float | None
    """When ESPN sent the change, and nothing for a whole document."""

    games: Mapping[int, LiveGame]
    stats: Mapping[tuple[int, int], Mapping[str, float]]
    """Each player's line for the game so far, by game and player, under the
    fantasy game's stat ids. A defense's id is -16000 less its club's."""


def _play(item: Mapping[str, Any], drive: int | None) -> dict[str, Any]:
    fields = {name: kept_field(item[name]) for name in _COPIED if name in item}
    fields["type"] = kept_field(item["playType"])
    fields["period"] = {"number": item["period"]}
    fields["clock"] = {"value": item["clock"]}
    for spot in ("start", "end"):
        if "team" in fields.get(spot, {}):
            fields[spot]["team"] = int(fields[spot]["team"])
    if drive is not None:
        fields["drive"] = drive
    # The fantasy game's own team quarterback, who is not a player, is listed
    # beside the passer under a negative id.
    participants = [
        {
            "athlete": int(player["playerId"]),
            "order": player["order"],
            "type": player["type"],
        }
        for player in item.get("players") or ()
        if int(player["playerId"]) > 0
    ]
    if participants:
        fields["participants"] = participants
    return fields


def _provisional(item: Mapping[str, Any]) -> bool:
    """Whether this is the entry ESPN gives an extra point at first, with a negative
    id and the score after it, until it joins the touchdown's own play."""
    return str(item.get("playId", "")).startswith("-")


def _listed(event: Mapping[str, Any]) -> Iterator[tuple[Mapping[str, Any], str]]:
    """Copies in order of precedence, last play preferred. An edit to the
    description can arrive on any of them first."""
    for source, items in (
        ("scoringPlays", event.get("scoringPlays")),
        ("recentPlays", event.get("recentPlays")),
        ("drive", (event.get("drive") or {}).get("plays")),
        ("lastPlay", [event.get("lastPlay")]),
    ):
        for item in items or ():
            if item and not _provisional(item):
                yield item, source


def _game(
    event: Mapping[str, Any], injuries: Mapping[int, Mapping[str, Any]]
) -> LiveGame:
    drive = event.get("drive") or {}
    drive_id = int(drive["id"]) if drive.get("id") else None
    last = event.get("lastPlay") or {}
    plays: dict[int, dict[str, Any]] = {}
    descriptions = {}
    for item, source in _listed(event):
        try:
            play_id = int(item["playId"])
            if isinstance(text := item.get("text"), str):
                descriptions[source, play_id] = text
            fields = _play(item, drive_id if source == "drive" else None)
        except (LookupError, TypeError, ValueError) as failure:
            # Its game's list still gives it, and the other games go on.
            _logger.warning("play unread", extra={"detail": repr(failure)})
            continue
        # Copies need not carry the same fields.
        plays.setdefault(play_id, {}).update(fields)
    return LiveGame(
        under_way=event["status"] == "in",
        state={
            "status": event["status"],
            "type": event["fullStatus"]["type"]["name"],
            "period": event["period"],
            "clock": event["clock"],
            "percentComplete": event["percentComplete"],
            "competitors": [
                {
                    "id": int(side["id"]),
                    "homeAway": side["homeAway"],
                    # Empty before the game starts.
                    "score": side["score"] if side["score"] != "" else None,
                }
                for side in event["competitors"]
            ],
            "drive": {
                "id": drive_id,
                "teamId": int(drive["teamId"]) if drive.get("teamId") else None,
                "over": bool(drive.get("end")),
            },
            "lastPlay": int(last["playId"])
            if last.get("playId") and not _provisional(last)
            else None,
        },
        plays=plays,
        descriptions=descriptions,
        injuries=injuries,
    )


def parse_live_games(
    document: Any, *, message: int = 0, sent_at: float | None = None
) -> LiveGames:
    stats = {}
    injuries: dict[int, dict[int, Mapping[str, Any]]] = {}
    for player, line in document["statistics"].items():
        if not line.get("gameId"):
            continue
        game_id, player_id = int(line["gameId"]), int(player)
        stats[game_id, player_id] = dict(line["stats"])
        if isinstance(report := line.get("injury"), dict):
            # Later patches can change nested fields such as type.id in place.
            injuries.setdefault(game_id, {})[player_id] = deepcopy(report)
    return LiveGames(
        message=message,
        sent_at=sent_at,
        games={
            int(event["id"]): _game(event, injuries.get(int(event["id"]), {}))
            for event in document["events"]
        },
        stats=stats,
    )


def _apply(document: Any, changes: list[dict[str, Any]]) -> bool:
    """Change the document in place, returning whether a game started or
    ended."""
    events = document["events"]
    before = [(one["id"], one["status"], one["percentComplete"]) for one in events]
    apply_patch(document, changes, in_place=True)
    changed: dict[int, set[str]] = {}
    for change in changes:
        if found := _FIELD.match(change["path"]):
            changed.setdefault(int(found[1]), set()).add(found[2])
    for index, names in changed.items():
        event = events[index]
        game_id, status, played = before[index]
        # ESPN moves a game by rewriting the entries it passes, ids included, so
        # with a new id `before` is another game's.
        stayed = event["id"] == game_id
        if (
            (stayed and status == "post" and names & _PROGRESS)
            or (stayed and event["percentComplete"] < played - SET_BACK)
            or (event["status"] == "pre" and event["percentComplete"] > 0)
            # A play's id begins with its game's.
            or any(
                not str(play_id).startswith(event["id"])
                for item, _ in _listed(event)
                if (play_id := item.get("playId")) is not None
            )
        ):
            raise _Misplaced(f"{sorted(names)} of game {event['id']}")
    return {one["id"]: one["status"] for one in events} != {
        game_id: status for game_id, status, _ in before
    }


def _changes(
    envelope: Mapping[str, Any],
) -> tuple[float | None, list[dict[str, Any]]]:
    payload = envelope["pl"]
    if envelope.get("~c"):
        payload = zlib.decompress(base64.b64decode(payload))
    sent = envelope.get("ts")
    return (
        None if sent is None else sent / 1000,
        json.loads(payload) if isinstance(payload, str | bytes) else payload,
    )


type Connect = Callable[[str], AbstractAsyncContextManager[ClientConnection]]


def _connect(address: str) -> AbstractAsyncContextManager[ClientConnection]:
    # A push has no stated bound, and the first after a quiet spell can pass
    # the library's megabyte.
    return connect(address, max_size=None)


async def follow_games(
    client: PageClient, *, connect: Connect = _connect
) -> AsyncGenerator[LiveGames | None]:
    """Every game as it stands on connecting and again after each change ESPN
    pushes, and nothing for a frame that changes none, which still says the
    last state stands. Ends once a day, between games."""
    try:
        host = json.loads(await _page(client, FASTCAST))
        address = (
            f"wss://{host['ip']}:{host['securePort']}/FastcastService/pubsub"
            f"/profiles/12000?TrafficManager-Token={host['token']}"
        )
        async with connect(address) as socket:
            async for games in _follow(client, socket):
                yield games
    # A silent connection's `TimeoutError` is an `OSError`.
    except (WebSocketException, OSError) as failure:
        raise SourceUnreachableError(_OPERATION, type(failure).__name__) from failure
    except (
        AttributeError,
        LookupError,
        TypeError,
        ValueError,
        zlib.error,
    ) as failure:
        raise SourceUnreadableError(_OPERATION, repr(failure)) from failure


async def _page(client: PageClient, address: str) -> str:
    page = await client.get_page(
        operation=_OPERATION, dataset=LIVE_GAMES, url=address, max_age=0.0
    )
    return page.text


async def _follow(
    client: PageClient, socket: ClientConnection
) -> AsyncGenerator[LiveGames | None]:
    await socket.send(json.dumps({"op": "C"}))
    began = time.monotonic()
    doubted_at: float | None = began
    """Since when there has been no document to trust."""

    document: Any = None
    address, first = "", 0
    """Where the first whole document was, and the message it was saved at."""

    message = 0
    due = False
    """Whether to take the next whole document ESPN saves."""

    while (
        document is None
        or time.monotonic() - began < RENEW
        or any(event["status"] == "in" for event in document["events"])
    ):
        async with asyncio.timeout(SILENCE):
            frame = json.loads(await socket.recv())
        if doubted_at is not None and time.monotonic() - doubted_at > DOUBTED:
            raise SourceUnavailableError(_OPERATION, "no document to trust")
        operation = frame.get("op")
        if operation in ("C", "S") and frame.get("rc") != 200:
            raise SourceUnavailableError(
                _OPERATION, f"{operation} was answered {frame.get('rc')}"
            )
        if operation == "C":
            await socket.send(json.dumps({"op": "S", "sid": frame["sid"], "tc": TOPIC}))
        elif operation == "H":
            # The payload is the document's address, and `mid` the last message
            # the document already holds.
            address, first = frame["pl"], frame["mid"]
            message = first
            document = json.loads(await _page(client, address))
            doubted_at = None
            yield parse_live_games(document, message=message)
        elif operation == "I" and document is not None:
            # A document now stands saved with every change before this message,
            # at the first one's address with this message's number.
            lost = frame["mid"] != message + 1
            message = frame["mid"]
            if due or lost:
                before, after = address.split(f"/{first}/")
                latest = f"{before}/{message}/{after}"
                document = json.loads(await _page(client, latest))
                due, doubted_at = False, None
                yield parse_live_games(document, message=message)
            else:
                yield None
        # What was pushed between the document and the subscription is sent
        # again as `R`.
        elif operation in ("P", "R") and document and frame["mid"] > message:
            envelope = json.loads(frame["pl"])
            if "edgeUrl" in envelope:
                # In place of changes, the address of a whole document to go on
                # from. ESPN reorders its games this way.
                message = frame["mid"]
                document = json.loads(await _page(client, envelope["edgeUrl"]))
                due, doubted_at = False, None
                yield parse_live_games(document, message=message)
                continue
            sent_at, changes = _changes(envelope)
            # Messages are numbered without a gap, so a gap is a change lost.
            lost = frame["mid"] != message + 1
            message = frame["mid"]
            if doubted_at is None and not lost:
                try:
                    # ESPN reorders its games after one starts or ends.
                    due |= _apply(document, changes)
                except (
                    _Misplaced,
                    LookupError,
                    JsonPatchException,
                    JsonPointerException,
                ) as failure:
                    _logger.info("change not placed", extra={"detail": repr(failure)})
                else:
                    yield parse_live_games(document, message=message, sent_at=sent_at)
                    continue
            # The document can no longer be trusted, so it says nothing more.
            due, doubted_at = True, doubted_at or time.monotonic()
        elif doubted_at is None:
            yield None
