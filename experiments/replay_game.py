"""Play a finished NFL game again as one still to come this week, from a local
stand-in for ESPN's websocket to the matchup page.

The recorder, the reference and model services, and the dashboard run as installed,
on a copy of a checkout's state. The recorder reads ESPN for everything but the live
games. Two things are not ESPN's: what its websocket pushes, and when the game kicks
off.
"""

import argparse
import asyncio
import json
import os
import shutil
import signal
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from contextlib import AbstractAsyncContextManager, aclosing, closing, suppress
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from http import HTTPStatus
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import urlopen

import fantasy_recorder
import httpx
from fantasy_data import (
    PageClient,
    follow_games,
    live_games,
    live_starts,
    open_client,
    read_plays,
)
from fantasy_data.game_inputs import GameInput, game_inputs
from fantasy_engine.nfl_model import defense
from fantasy_state import (
    LIVE,
    NFL_GAME,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    Fact,
    Reading,
    SqliteHistory,
    league_at,
    nfl_players_at,
    nfl_schedule_at,
    open_history,
    read_installation,
    schedule_at,
)
from jsonpatch import make_patch
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

LONGEST = 45
"""Seconds a gap between two plays is cut to, before the speed."""

SCORE_AFTER, STATS_AFTER = 2, 6
"""Seconds the score and the stat lines follow a play by, before the speed."""

HEARTBEAT = 10
"""Seconds between the frames that say a quiet connection is alive, as ESPN's do."""

VOLUME = {1: 0, 2: 23, 3: 58, 4: 58, 5: 84}
"""The stat that ranks a club's players at each position."""


class Feed:
    """ESPN's side of the connection: one whole document, then changes to it."""

    def __init__(self, document: dict[str, Any], after: int) -> None:
        """Numbers its messages from `after`, the last one kept from ESPN, since the
        recorder passes over an older one."""
        self.latest = after + 1
        self.saved = {self.latest: json.dumps(document)}
        self.sockets: set[ServerConnection] = set()

    async def serve(self, socket: ServerConnection) -> None:
        await socket.recv()
        await socket.send(json.dumps({"op": "C", "rc": 200, "sid": "replay"}))
        await socket.recv()
        await socket.send(json.dumps({"op": "S", "rc": 200}))
        page = f"https://replay/{self.latest}"
        await socket.send(json.dumps({"op": "H", "mid": self.latest, "pl": page}))
        self.sockets.add(socket)
        try:
            with suppress(ConnectionClosed):
                while True:
                    await asyncio.sleep(HEARTBEAT)
                    await socket.send(json.dumps({"op": "B"}))
        finally:
            self.sockets.discard(socket)

    def page(self, socket: ServerConnection, request: Request) -> Response | None:
        """The pages a follower reads over HTTP: where to connect, then a whole
        document by its number."""
        if "Upgrade" in request.headers:
            return None
        number = request.path.strip("/")
        host = json.dumps({"ip": "replay", "securePort": 1, "token": ""})
        text = self.saved[int(number)] if number.isdigit() else host
        return socket.respond(HTTPStatus.OK, text)

    def push(self, document: dict[str, Any]) -> None:
        text = json.dumps(document)
        changes = make_patch(json.loads(self.saved[self.latest]), json.loads(text))
        self.latest += 1
        self.saved[self.latest] = text
        body = {"ts": time.time() * 1000, "~c": 0, "pl": changes.patch}
        frame = json.dumps({"op": "P", "mid": self.latest, "pl": json.dumps(body)})
        # It passes over a follower that has just left to connect again.
        broadcast(self.sockets, frame)


def kicked_off(fact: Fact, game_id: int, at: float) -> Fact:
    """The schedule's entry for the game with its kickoff moved, and any other
    fact as it is."""
    if fact.table != "nfl_schedule" or fact.key[1:] != (NFL_GAME, game_id):
        return fact
    record = json.loads(fact.values[0]) | {"date": int(at * 1000)}
    return replace(fact, values=(json.dumps(record),))


def record(port: int, game_id: int, kickoff: Path) -> None:
    """The recorder's own process, following the stand-in in place of ESPN."""

    async def page(request: httpx.Request) -> httpx.Response:
        async with httpx.AsyncClient() as client:
            return await client.get(f"http://127.0.0.1:{port}{request.url.path}")

    def local(_: str) -> AbstractAsyncContextManager[ClientConnection]:
        return connect(f"ws://127.0.0.1:{port}", max_size=None)

    pages = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(page)))
    template = fantasy_recorder.SOURCES[TEMPLATE]

    async def read(clients: fantasy_recorder.Clients) -> Reading:
        found = await template.read(clients)
        if not kickoff.exists():
            return found
        at = float(kickoff.read_text())
        return replace(
            found, facts=tuple(kicked_off(one, game_id, at) for one in found.facts)
        )

    fantasy_recorder.SOURCES = {
        **fantasy_recorder.SOURCES,
        TEMPLATE: replace(template, read=read),
    }
    fantasy_recorder.serve = partial(
        fantasy_recorder.serve, follow=lambda _: follow_games(pages, connect=local)
    )
    fantasy_recorder.main()


class Game:
    """The finished game's plays under the new game's ids, clubs, and players."""

    def __init__(
        self,
        plays: list[tuple[int, dict[str, Any]]],
        *,
        old: tuple[int, int, int],
        new: GameInput,
        positions: dict[int, int],
        clubs: dict[int, dict[str, Any]],
    ) -> None:
        old_id, *old_clubs = old
        self.id = new.game.game_id
        self.clubs = new.game.home_team_id, new.game.away_team_id
        self.club = dict(zip(old_clubs, self.clubs, strict=True))
        self.sides = new.sides
        self.players = self._cast(plays, new, positions)

        def spellings(club: int) -> tuple[str, str]:
            one = clubs[club]
            abbrev = live_starts._GAMEBOOK.get(one["abbrev"], one["abbrev"])
            return abbrev, f"{one['location']} {one['name']}"

        spelled = {
            before: after
            for was, now in self.club.items()
            for before, after in zip(spellings(was), spellings(now), strict=True)
        }
        self.plays = [
            (
                int(str(play_id).replace(str(old_id), str(self.id), 1)),
                self._relabelled(fields, spelled),
            )
            for play_id, fields in plays
        ]

    def _cast(
        self,
        plays: list[tuple[int, dict[str, Any]]],
        new: GameInput,
        positions: dict[int, int],
    ) -> dict[int, int]:
        """Who plays whom: the busiest at each position of the old club is the
        one projected for most at it on the new."""
        used: defaultdict[tuple[int, int], Counter[int]] = defaultdict(Counter)
        for _, fields in plays:
            for one in fields.get("participants", ()):
                position = positions.get(one["athlete"])
                club = self.club.get(fields["start"].get("team"))
                if club is not None and one["type"] in ("passer", "rusher", "receiver"):
                    if position in (1, 2, 3, 4):
                        used[club, position][one["athlete"]] += 1
                elif one["type"] == "patScorer" and position == 5 and club is not None:
                    used[club, 5][one["athlete"]] += 1
        found = {}
        for (club, position), busy in used.items():
            side = new.sides[self.clubs.index(club)]
            ranked = sorted(
                (
                    player
                    for player in side
                    if new.positions[player] == position and new.sits[player] < 0.5
                ),
                key=lambda player: -side[player].get(VOLUME[position], 0),
            )
            found |= dict(zip((one for one, _ in busy.most_common()), ranked))
        return found

    def _relabelled(
        self, fields: dict[str, Any], spelled: dict[str, str]
    ) -> dict[str, Any]:
        fields = json.loads(json.dumps(fields))
        for spot in ("start", "end"):
            if "team" in fields.get(spot, {}):
                fields[spot]["team"] = self.club[fields[spot]["team"]]
        fields["participants"] = [
            one | {"athlete": self.players[one["athlete"]]}
            for one in fields.get("participants", ())
            if one["athlete"] in self.players
        ]
        for was, now in spelled.items():
            fields["text"] = fields["text"].replace(was, now)
        return fields

    def lines(self, count: int) -> dict[int, Counter[int]]:
        """Every player's and defense's line after so many plays, from the plays.
        Stats 120 and 127 are the points and yards a defense has allowed."""
        lines: defaultdict[int, Counter[int]] = defaultdict(Counter)
        sides = {club: side for side, club in enumerate(self.clubs)}
        defenses = [one for side in self.sides if (one := defense(side)) is not None]
        for one in defenses:
            lines[one][127] = 0
        for _, fields in self.plays[:count]:
            for player, _, credit in (
                *live_starts._credits(fields),
                *live_starts._defense_credits(fields, defenses, sides),
            ):
                lines[player].update(credit)
            kind = fields["type"]["id"]
            side = sides.get(fields["start"].get("team"))
            if side is not None and kind in ("3", "5", "7", "24", "67", "68"):
                lines[defenses[1 - side]][127] += int(fields.get("statYardage") or 0)
        home, away = self.score(count)
        lines[defenses[0]][120], lines[defenses[1]][120] = away, home
        return lines

    def score(self, count: int) -> tuple[int, int]:
        if not count:
            return 0, 0
        fields = self.plays[count - 1][1]
        return int(fields["homeScore"]), int(fields["awayScore"])

    def document(
        self, count: int, *, scored: int = 0, lined: int = 0, clock: float | None = None
    ) -> dict[str, Any]:
        """The feed with `count` plays shown, the score as of `scored` of them,
        and the stat lines as of `lined`. The game has not begun at -1."""
        if count < 0:
            return {
                "events": [
                    {
                        "id": str(self.id),
                        "status": "pre",
                        "fullStatus": {"type": {"name": "STATUS_SCHEDULED"}},
                        "period": 0,
                        "clock": "0:00",
                        "percentComplete": 0.0,
                        "competitors": [
                            {"id": str(club), "homeAway": side, "score": ""}
                            for club, side in zip(
                                self.clubs, ("home", "away"), strict=True
                            )
                        ],
                        "drive": {},
                        "lastPlay": {},
                        "recentPlays": [],
                        "scoringPlays": [],
                    }
                ],
                "statistics": {},
            }
        shown = self.plays[:count]
        last = shown[-1][1] if shown else None
        period = last["period"]["number"] if last else 1
        left = last["clock"]["value"] if last else 900
        if clock is not None:
            left = max(0, min(left, clock))
        kind = last["type"]["id"] if last else ""
        name = {
            live_starts.END_OF_GAME: "STATUS_FINAL",
            live_starts.HALFTIME: "STATUS_HALFTIME",
            live_starts.END_PERIOD: "STATUS_END_PERIOD",
        }.get(kind, "STATUS_IN_PROGRESS")
        status = "post" if name == "STATUS_FINAL" else "in"
        played = 100 * (900 * min(period, 4) - left * (period < 5)) / 3600
        items = [self._pushed(*play, latest=play is shown[-1]) for play in shown]
        home, away = self.score(scored)
        drive = last["drive"] if last and "drive" in last else None
        return {
            "events": [
                {
                    "id": str(self.id),
                    "status": status,
                    "fullStatus": {"type": {"name": name, "state": status}},
                    "period": period,
                    "clock": f"{int(left) // 60}:{int(left) % 60:02d}",
                    "percentComplete": 100.0 if status == "post" else max(played, 0.1),
                    "competitors": [
                        {"id": str(club), "homeAway": side, "score": float(points)}
                        for club, side, points in zip(
                            self.clubs, ("home", "away"), (home, away), strict=True
                        )
                    ],
                    "drive": {
                        "id": str(drive),
                        "teamId": str(last["start"].get("team", self.clubs[0])),
                        "plays": [],
                    }
                    if last and drive
                    else {},
                    "lastPlay": items[-1] if items else {},
                    "recentPlays": items,
                    "scoringPlays": [],
                }
            ],
            "statistics": {
                str(player): {
                    "id": player,
                    "gameId": str(self.id),
                    "stats": {str(stat): value for stat, value in line.items()},
                }
                for player, line in self.lines(lined).items()
            },
        }

    def _pushed(
        self, play_id: int, fields: dict[str, Any], *, latest: bool
    ) -> dict[str, Any]:
        copied = {
            name: fields[name]
            for name in live_games._COPIED
            if name != "wallclock" and name in fields
        }
        # A push leaves the time off the latest play.
        at = {} if latest else {"wallclock": fields["shown"]}
        return (
            copied
            | at
            | {
                "playId": str(play_id),
                "playType": fields["type"],
                "period": fields["period"]["number"],
                "clock": fields["clock"]["value"],
                "players": [
                    {
                        "playerId": one["athlete"],
                        "order": one["order"],
                        "type": one["type"],
                    }
                    for one in fields["participants"]
                ],
            }
        )


def copy_state(source: Path, root: Path) -> None:
    state = root / ".run/state"
    state.mkdir(parents=True)
    with (
        closing(
            sqlite3.connect(f"file:{source / 'history.sqlite3'}?mode=ro", uri=True)
        ) as was,
        closing(sqlite3.connect(state / "history.sqlite3")) as now,
    ):
        was.backup(now)
    # The recorder reads the league with the checkout's own login.
    for name in ("espn-profile.json", "espn-credentials.json"):
        shutil.copy(source / name, state / name)
    os.environ[STATE_DIR_VARIABLE] = str(state)


def choose(history: SqliteHistory, wanted: int | None, at: int) -> GameInput:
    """The game of the week asked for, or the one the owner's matchup starts
    most players in, among those yet to kick off."""
    installation = read_installation()
    season = installation.season
    where: Any = {"season": season, "league_id": installation.league_id, "at": at}
    league, schedule = league_at(history, **where), schedule_at(history, **where)
    assert league is not None and schedule is not None
    week = league.league.current_scoring_period
    now = datetime.now(UTC)
    games = {
        one.game.game_id: one
        for one in game_inputs(history, season=season, week=week, now=now)
        if one.incomplete is None and one.game.kickoff and one.game.kickoff > now
    }
    if wanted is not None:
        return games[wanted]
    teams = next(
        [side.team_id for side in (one.home, one.away) if side is not None]
        for one in schedule.current()
        if installation.team_id
        in (one.home.team_id, one.away.team_id if one.away else None)
    )
    slots = league.league.roster.starting_slot_counts
    started = {
        entry["playerId"]
        for team, roster in history.league_state(**where, kind="roster").items()
        for entry in roster
        if team in teams and entry["lineupSlotId"] in slots
    }
    return max(games.values(), key=lambda one: len(started & one.positions.keys()))


def page(port: str) -> dict[str, Any]:
    with urlopen(f"{port}/api/matchup", timeout=5) as answer:
        return json.load(answer)


async def report(address: str, moments: dict[float, str]) -> None:
    """Say what the page shows once it has caught up with each moment."""
    while True:
        await asyncio.sleep(0.1)
        try:
            shown = await asyncio.to_thread(page, address)
        except OSError:
            continue
        for at in [
            one for one in moments if one <= shown.get("forecast", {}).get("at", 0)
        ]:
            what = moments.pop(at)
            own = max(
                (one for one in shown["matchups"] if one["odds"]),
                key=lambda one: one["home"]["mine"] or one["away"]["mine"],
            )
            home, away = own["home"], own["away"]
            effects = [
                f"\n    {100 * one['effect']:+.1f} to the home team from"
                f" {one['plays']} plays"
                for one in own["games"]
                if one["effect"]
            ]
            print(
                f"{what}\n    {home['name']} {home['points']:.1f},"
                f" {away['name']} {away['points']:.1f}, home wins"
                f" {own['odds']['win_chance']:.1%} ± {100 * own['odds']['error']:.1f},"
                f" {time.time() - at:.1f} s after" + "".join(effects),
                flush=True,
            )


async def finished_plays(game_id: int) -> list[tuple[int, dict[str, Any]]]:
    async with aclosing(open_client()) as client:
        listed = await read_plays(client, game_id)
    return [(one.play_id, dict(one.fields)) for one in listed.plays]


def replay(args: argparse.Namespace, root: Path) -> None:
    copy_state(args.state, root)
    history = open_history()
    plays = asyncio.run(finished_plays(args.game))
    latest = history.latest_attempt()
    assert latest is not None
    season = read_installation().season
    schedule = nfl_schedule_at(history, season=season, at=latest.attempt_id)
    assert schedule is not None
    was = next(one for one in schedule.games.values() if one.game_id == args.game)
    upcoming = choose(history, args.as_game, latest.attempt_id)
    clubs = history.nfl_schedule(season=season, kind="club", at=latest.attempt_id)
    known = nfl_players_at(
        history, season=season, week=upcoming.game.scoring_period, at=latest.attempt_id
    )
    game = Game(
        plays,
        old=(args.game, was.home_team_id, was.away_team_id),
        new=upcoming,
        positions={player: one.default_position_id for player, one in known.items()},
        clubs=dict(clubs),
    )
    names = [clubs[club]["abbrev"] for club in (game.clubs[1], game.clubs[0])]
    begin = next(
        i
        for i, (_, one) in enumerate(game.plays)
        if one["period"]["number"] >= args.quarter
    )
    # Long enough ago that a stat line is taken to have their credits already.
    for _, one in game.plays[:begin]:
        one["shown"] = datetime.fromtimestamp(time.time() - 600, UTC).isoformat()

    asyncio.run(run(args, history, game, begin, root, names))


async def run(
    args: argparse.Namespace,
    history: SqliteHistory,
    game: Game,
    begin: int,
    root: Path,
    names: list[str],
) -> None:
    latest = history.latest_attempt()
    assert latest is not None
    heard = history.last_kept(
        source=LIVE, season=read_installation().season, at=latest.attempt_id
    )
    feed = Feed(game.document(-1), (heard and heard.scope or {}).get("message", 0))
    moments: dict[float, str] = {}
    kickoff = root / "kickoff"
    programs = Path(sys.executable).parent
    log = (root / "services.log").open("w")
    async with serve(feed.serve, "127.0.0.1", 0, process_request=feed.page) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        recorder = get_context("spawn").Process(
            target=record, args=(port, game.id, kickoff)
        )
        recorder.start()
        reference = await asyncio.create_subprocess_exec(
            programs / "fantasy-reference-service", cwd=root, stderr=log
        )
        model = await asyncio.create_subprocess_exec(
            programs / "fantasy-model-service", cwd=root, stderr=log
        )
        dashboard = await asyncio.create_subprocess_exec(
            programs / "fantasy-dashboard-preview",
            cwd=root,
            stdout=asyncio.subprocess.PIPE,
            stderr=log,
        )
        reporting = None
        try:
            assert dashboard.stdout is not None
            address = (await dashboard.stdout.readline()).decode().split()[-1]
            address = address.rstrip("/")
            print(f"{names[0]} at {names[1]}, played as game {args.game} was")
            print(f"Watch {address}/matchup")
            print(f"State and logs, until it stops: {root}")
            print("Press Enter to kick off.", flush=True)
            await asyncio.to_thread(sys.stdin.readline)
            kick_off(history, game.id, kickoff)
            reporting = asyncio.create_task(report(address, moments))
            feed.push(game.document(begin, scored=begin, lined=begin))
            await play(feed, game, begin, args.speed, moments)
            print("The game is over. Ctrl-C stops the page.", flush=True)
            await asyncio.Event().wait()
        finally:
            if reporting is not None:
                reporting.cancel()
            recorder.terminate()
            for service in (reference, model, dashboard):
                service.terminate()
                await service.wait()
            recorder.join()
            log.close()
            history.close()


def kick_off(history: SqliteHistory, game_id: int, kickoff: Path) -> None:
    """Move the game's kickoff to now, which locks its players as the real one
    would. The recorder keeps it there at each read of the schedule after."""
    now = time.time()
    kickoff.write_text(str(now))
    season = read_installation().season
    latest = history.latest_attempt()
    assert latest is not None
    read = history.last_kept(source=TEMPLATE, season=season, at=latest.attempt_id)
    assert read is not None
    games = history.nfl_schedule(season=season, kind=NFL_GAME, at=latest.attempt_id)
    fact = Fact(
        "nfl_schedule", (season, NFL_GAME, game_id), (json.dumps(games[game_id]),)
    )
    history.record_attempt(
        source=TEMPLATE,
        started_at=now,
        finished_at=now,
        outcome="read",
        season=season,
        scope=read.scope,
        facts=(kicked_off(fact, game_id, now),),
    )


async def play(
    feed: Feed, game: Game, begin: int, speed: float, moments: dict[float, str]
) -> None:
    for count in range(begin + 1, len(game.plays) + 1):
        fields = game.plays[count - 1][1]
        before = game.plays[count - 2][1] if count > 1 else fields
        gap = seconds_between(before, fields) / speed
        late = min(STATS_AFTER / speed, gap / 2)
        # The clock runs down before the play, which redraws nothing.
        await asyncio.sleep(gap / 2)
        running = before["clock"]["value"] - 3
        if fields["period"] == before["period"]:
            running = max(running, fields["clock"]["value"])
        past = count - 1
        feed.push(game.document(past, scored=past, lined=past, clock=running))
        await asyncio.sleep(gap / 2 - late)
        fields["shown"] = datetime.now(UTC).isoformat()
        minutes, seconds = divmod(int(fields["clock"]["value"]), 60)
        moments[time.time()] = (
            f"Q{fields['period']['number']} {minutes}:{seconds:02d}"
            f"  {fields['text'][:110]}"
        )
        feed.push(game.document(count, scored=past, lined=past))
        await asyncio.sleep(late * SCORE_AFTER / STATS_AFTER)
        feed.push(game.document(count, scored=count, lined=past))
        await asyncio.sleep(late * (1 - SCORE_AFTER / STATS_AFTER))
        feed.push(game.document(count, scored=count, lined=count))


def seconds_between(before: dict[str, Any], after: dict[str, Any]) -> float:
    if "wallclock" not in before or "wallclock" not in after:
        return LONGEST
    began, ended = (
        datetime.fromisoformat(one["wallclock"]).timestamp() for one in (before, after)
    )
    return min(LONGEST, max(3.0, ended - began))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=int, help="ESPN's id of a finished game")
    parser.add_argument(
        "--as-game",
        type=int,
        help="the id of a game still to be played this week, instead of the one the"
        " owner's matchup starts most players in",
    )
    parser.add_argument("--speed", type=float, default=10.0)
    parser.add_argument("--quarter", type=int, default=1, help="where to begin")
    parser.add_argument("--state", type=Path, default=Path(".run/state"))
    # Stopped this way too, it clears away its services and the copied login.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        with TemporaryDirectory(prefix="agm-replay-") as root:
            replay(parser.parse_args(), Path(root))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
