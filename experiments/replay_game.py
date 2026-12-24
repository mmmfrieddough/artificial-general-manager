"""Play a finished NFL game again as one still to come this week, from a local
stand-in for ESPN's websocket to the matchup page.

The recorder's own reader, the reference service, and the dashboard run on a
copy of a checkout's state, so the installation it came from is not touched.
"""

import argparse
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import AbstractAsyncContextManager, aclosing, closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import urlopen

import httpx
from fantasy_data import PageClient, follow_games, live_starts, open_client, read_plays
from fantasy_data.game_inputs import GameInput, game_inputs
from fantasy_engine.nfl_model import defense
from fantasy_recorder import Clients, _follow_live, _public
from fantasy_state import (
    LIVE,
    NFL_GAME,
    STATE_DIR_VARIABLE,
    TEMPLATE,
    Fact,
    SqliteHistory,
    credentials_path,
    league_at,
    nfl_players_at,
    nfl_schedule_at,
    open_history,
    read_installation,
    schedule_at,
)
from jsonpatch import make_patch
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import ServerConnection, serve

POLL = 300
"""Seconds between the reads the recorder would make beside the live games."""

LONGEST = 45
"""Seconds a gap between two plays is cut to, before the speed."""

SCORE_AFTER, STATS_AFTER = 2, 6
"""Seconds the score and the stat lines follow a play by, before the speed."""

VOLUME = {1: 0, 2: 23, 3: 58, 4: 58, 5: 84}
"""The stat that ranks a club's players at each position."""


class Feed:
    """ESPN's side of the connection: one whole document, then changes to it."""

    def __init__(self, document: dict[str, Any]) -> None:
        self.saved = {1: json.dumps(document)}
        self.latest = 1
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
            await socket.wait_closed()
        finally:
            self.sockets.discard(socket)

    def page(self, request: httpx.Request) -> httpx.Response:
        number = request.url.path.strip("/")
        if request.url.host == "replay":
            return httpx.Response(200, text=self.saved[int(number)])
        return httpx.Response(200, json={"ip": "replay", "securePort": 1, "token": ""})

    async def push(self, document: dict[str, Any]) -> None:
        text = json.dumps(document)
        changes = make_patch(json.loads(self.saved[self.latest]), json.loads(text))
        self.latest += 1
        self.saved[self.latest] = text
        body = {"ts": time.time() * 1000, "~c": 0, "pl": changes.patch}
        frame = json.dumps({"op": "P", "mid": self.latest, "pl": json.dumps(body)})
        for socket in list(self.sockets):
            await socket.send(frame)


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
        spelled = {
            live_starts._GAMEBOOK.get(clubs[was]["abbrev"], clubs[was]["abbrev"]): (
                live_starts._GAMEBOOK.get(clubs[now]["abbrev"], clubs[now]["abbrev"])
            )
            for was, now in self.club.items()
        } | {
            f"{clubs[was]['location']} {clubs[was]['name']}": (
                f"{clubs[now]['location']} {clubs[now]['name']}"
            )
            for was, now in self.club.items()
        }
        self.plays = [
            (int(str(play_id).replace(str(old_id), str(self.id), 1)), fields)
            for play_id, fields in (
                (play_id, self._relabelled(fields, spelled))
                for play_id, fields in plays
            )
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
                elif one["type"] in ("kicker", "patScorer") and position == 5:
                    # A kickoff starts with the receiving club at times.
                    scored = club if one["type"] == "patScorer" else None
                    if scored is not None:
                        used[scored, 5][one["athlete"]] += 1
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
        """Every player's and defense's line after so many plays, from the plays."""
        lines: defaultdict[int, Counter[int]] = defaultdict(Counter)
        sides = {club: side for side, club in enumerate(self.clubs)}
        defenses = [one for side in self.sides if (one := defense(side)) is not None]
        for one in defenses:
            lines[one].update({120: 0, 127: 0})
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
        self, count: int, *, scored: int, lined: int, clock: float | None = None
    ) -> dict[str, Any]:
        """The feed with `count` plays shown, the score as of `scored` of them,
        and the stat lines as of `lined`."""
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
            for name in (
                "sequenceNumber",
                "text",
                "awayScore",
                "homeScore",
                "scoringPlay",
                "statYardage",
                "start",
                "end",
            )
            if name in fields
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
    """A copy of the state, with a login that opens nothing."""
    state = root / ".run/state"
    state.mkdir(parents=True)
    with (
        closing(
            sqlite3.connect(f"file:{source / 'history.sqlite3'}?mode=ro", uri=True)
        ) as was,
        closing(sqlite3.connect(state / "history.sqlite3")) as now,
    ):
        was.backup(now)
    shutil.copyfile(source / "espn-profile.json", state / "espn-profile.json")
    os.environ[STATE_DIR_VARIABLE] = str(state)
    credentials_path().write_text('{"espn_s2": "none", "swid": "none"}')


def poll(history: SqliteHistory, *facts: Fact) -> None:
    """Keep each source's last read again, as a poll that found nothing new."""
    latest = history.latest_attempt()
    assert latest is not None
    for source in [one.source for one in history.sources()]:
        read = history.last_kept(
            source=source, season=read_installation().season, at=latest.attempt_id
        )
        if source == LIVE or read is None:
            continue
        now = time.time()
        history.record_attempt(
            source=source,
            started_at=now,
            finished_at=now,
            outcome="read",
            season=read_installation().season,
            scope=read.scope,
            facts=facts if source == TEMPLATE else (),
        )


def choose(history: SqliteHistory, wanted: int | None) -> GameInput:
    """The game of the week asked for, or the one the owner's matchup starts
    most players in, among those yet to kick off."""
    installation = read_installation()
    season = installation.season
    latest = history.latest_attempt()
    assert latest is not None
    where: Any = {"season": season, "league_id": installation.league_id}
    where["at"] = latest.attempt_id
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
            own = next(one for one in shown["matchups"] if one.get("odds"))
            for one in shown["matchups"]:
                if one["odds"] and (one["home"]["mine"] or one["away"]["mine"]):
                    own = one
            home, away = own["home"], own["away"]
            print(
                f"{what}\n    {home['name']} {home['points']:.1f},"
                f" {away['name']} {away['points']:.1f}, home wins"
                f" {own['odds']['win_chance']:.1%}, {time.time() - at:.1f} s after",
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
    upcoming = choose(history, args.as_game)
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
    for _, one in game.plays[:begin]:
        one["shown"] = datetime.fromtimestamp(time.time() - 600, UTC).isoformat()

    logs = root / "services.log"
    programs = Path(sys.executable).parent
    with logs.open("w") as log:
        services = [
            subprocess.Popen(
                [programs / "fantasy-reference-service"], cwd=root, stderr=log
            ),
            subprocess.Popen(
                [programs / "fantasy-dashboard-preview"],
                cwd=root,
                stdout=subprocess.PIPE,
                stderr=log,
                text=True,
            ),
        ]
    try:
        assert services[1].stdout is not None
        address = services[1].stdout.readline().split()[-1].rstrip("/")
        print(f"{names[0]} at {names[1]}, played as game {args.game} was")
        print(f"Watch {address}/matchup")
        print(f"State and logs, until it stops: {root}", flush=True)
        poll(history)
        if not args.now:
            print("Press Enter to start.", flush=True)
            sys.stdin.readline()
        asyncio.run(run(args, history, game, begin, address))
    finally:
        for service in services:
            service.terminate()
        history.close()


async def run(
    args: argparse.Namespace,
    history: SqliteHistory,
    game: Game,
    begin: int,
    address: str,
) -> None:
    season = read_installation().season
    latest = history.latest_attempt()
    assert latest is not None
    record = history.nfl_schedule(season=season, kind=NFL_GAME, at=latest.attempt_id)[
        game.id
    ]
    # The game kicks off now, which locks its players as the real one would.
    kickoff = json.dumps(record | {"date": int(time.time() * 1000)})
    poll(history, Fact("nfl_schedule", (season, NFL_GAME, game.id), (kickoff,)))

    feed = Feed(game.document(begin, scored=begin, lined=begin))
    moments: dict[float, str] = {}
    async with serve(feed.serve, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]

        def local(_: str) -> AbstractAsyncContextManager[ClientConnection]:
            return connect(f"ws://127.0.0.1:{port}", max_size=None)

        pages = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(feed.page)))
        clients = Clients(_public(), _public(), _public(), _public(), pages)
        tasks = [
            asyncio.create_task(
                _follow_live(
                    history, clients, lambda client: follow_games(client, connect=local)
                )
            ),
            asyncio.create_task(report(address, moments)),
        ]
        polled = time.monotonic()
        try:
            for count in range(begin + 1, len(game.plays) + 1):
                fields = game.plays[count - 1][1]
                before = game.plays[count - 2][1] if count > 1 else fields
                gap = seconds_between(before, fields) / args.speed
                late = min(STATS_AFTER / args.speed, gap / 2)
                # The clock runs down before the play, which redraws nothing.
                await asyncio.sleep(gap / 2)
                running = before["clock"]["value"] - 3
                if fields["period"] == before["period"]:
                    running = max(running, fields["clock"]["value"])
                await feed.push(
                    game.document(
                        count - 1, scored=count - 1, lined=count - 1, clock=running
                    )
                )
                await asyncio.sleep(gap / 2 - late)
                fields["shown"] = datetime.now(UTC).isoformat()
                moments[time.time()] = (
                    f"Q{fields['period']['number']} {fields['clock'].get('value', 0) // 60:.0f}:"
                    f"{fields['clock'].get('value', 0) % 60:02.0f}  {fields['text'][:110]}"
                )
                await feed.push(game.document(count, scored=count - 1, lined=count - 1))
                await asyncio.sleep(late * SCORE_AFTER / STATS_AFTER)
                await feed.push(game.document(count, scored=count, lined=count - 1))
                await asyncio.sleep(late * (1 - SCORE_AFTER / STATS_AFTER))
                await feed.push(game.document(count, scored=count, lined=count))
                if time.monotonic() - polled > POLL:
                    polled = time.monotonic()
                    poll(history)
            print("The game is over. Ctrl-C stops the page.", flush=True)
            while True:
                await asyncio.sleep(POLL)
                poll(history)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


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
    parser.add_argument("--now", action="store_true", help="do not wait for Enter")
    try:
        with TemporaryDirectory(prefix="agm-replay-") as root:
            replay(parser.parse_args(), Path(root))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
