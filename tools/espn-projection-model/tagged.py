"""Fit how often a back, receiver, or tight end is done for the game when ESPN's
injury tag comes during it with nothing said of him in a play.

Reads the tags and projections an installation's recorder kept, and each game's
play list from ESPN, without credentials. The lists are kept beside the other
downloads, since each takes a request."""

import argparse
import gzip
import json
import re
import sqlite3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import numpy as np
from fantasy_data.live_injuries import ANNOUNCEMENT, announced_player
from fantasy_data.live_starts import _GAMEBOOK
from fantasy_engine.play_by_play.parameters import parameters
from fetch import SCOREBOARD, fetch
from live_cases import RB, TE, WR

PLAYS = (
    "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl"
    "/events/{game}/competitions/{game}/plays?limit=500"
)
DELAYS = np.array([0, 1, 5, np.inf])


def schedule(season, week):
    for event in fetch(SCOREBOARD.format(season=season, week=week))["events"]:
        if not event["status"]["type"]["completed"]:
            continue
        clubs = {}
        for side in event["competitions"][0]["competitors"]:
            name = side["team"]["abbreviation"]
            clubs[_GAMEBOOK.get(name, name)] = clubs[name] = int(side["id"])
        yield int(event["id"]), week, clubs


def number(ref):
    return int(re.search(r"/(\d+)(?:\?|$)", ref["$ref"])[1])


def read_list(directory, game):
    """Each play's time, the club that started with the ball, and the play as the
    live reader takes it."""
    path = directory / "plays" / f"{game}.json.gz"
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(
            gzip.compress(json.dumps(fetch(PLAYS.format(game=game))).encode())
        )
    plays = []
    for item in json.loads(gzip.decompress(path.read_bytes()))["items"]:
        if "wallclock" not in item:
            continue
        team = item.get("start", {}).get("team")
        participants = [
            {"athlete": number(one["athlete"]), "type": one.get("type")}
            for one in item.get("participants", ())
            if "athlete" in one
        ]
        plays.append(
            (
                datetime.fromisoformat(item["wallclock"]).timestamp(),
                team and number(team),
                {"text": item.get("text", ""), "participants": participants},
            )
        )
    return sorted(plays, key=lambda play: play[0])


class History:
    def __init__(self, path, season):
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.tags = defaultdict(list)
        self.known = {}
        for pid, at, name, club, position, tag in db.execute(
            "SELECT player_id, finished_at, name, pro_team_id, position_id, injury_status"
            " FROM players p JOIN attempts a ON a.id = attempt_id WHERE p.season = ?"
            " ORDER BY attempt_id",
            (season,),
        ):
            self.tags[pid].append((at, club, tag))
            # Recorded later than the tags in older histories, and unchanging.
            if name and position:
                self.known[pid] = name, position
        self.lines = defaultdict(list)
        for pid, week, at, stats in db.execute(
            "SELECT player_id, week, finished_at, stats FROM projections p"
            " JOIN attempts a ON a.id = attempt_id"
            " WHERE p.season = ? AND split = 'week' ORDER BY attempt_id",
            (season,),
        ):
            self.lines[pid, week].append((at, stats))

    def rosters(self, clubs, week, kickoff):
        """Each club's players projected for work, as returns.py takes them."""
        teams = {club: {} for club in clubs.values()}
        work = {}
        for pid, (name, position) in self.known.items():
            club = next(
                (c for at, c, _ in reversed(self.tags[pid]) if at <= kickoff), None
            )
            line = next(
                (s for at, s in reversed(self.lines[pid, week]) if at <= kickoff), None
            )
            if club in teams and position in (RB, WR, TE) and line:
                stats = json.loads(line)
                work[pid] = stats.get("23", 0) + stats.get("58", 0)
                if work[pid] >= 2:
                    teams[club][pid] = name
        return teams, work


def cases(history, plays, clubs, week):
    """For each player tagged during the game and not announced hurt before it: his
    projected work, each snap of his offense after the tag and whether he got
    the ball on it."""
    kickoff, final = plays[0][0], plays[-1][0]
    teams, work = history.rosters(clubs, week, kickoff)
    read = {i: play for i, (_, _, play) in enumerate(plays)}
    announced = defaultdict(list)
    for at, _, play in plays:
        for club, called, _ in ANNOUNCEMENT.findall(play["text"]):
            if club in clubs:
                pid = announced_player(called, teams[clubs[club]], read)
                announced[pid].append(at)
    for club, team in teams.items():
        for pid in team:
            tags = history.tags[pid]
            tagged = next(
                (
                    at
                    for (_, _, was), (at, _, tag) in pairwise(tags)
                    if kickoff < at < final
                    and was in (None, "ACTIVE")
                    and tag in ("QUESTIONABLE", "DOUBTFUL")
                ),
                None,
            )
            if tagged is None or any(at <= tagged for at in announced[pid]):
                continue
            snaps = [
                any(
                    one["athlete"] == pid and one["type"] in ("rusher", "receiver")
                    for one in play["participants"]
                )
                for at, side, play in plays
                if at > tagged
                and side == club
                and any(
                    one["type"] in ("passer", "rusher") for one in play["participants"]
                )
            ]
            if snaps:
                yield work[pid], snaps


def chances(out, prior):
    """The chances of missing 0, 1, or 5 snaps, or the rest of the game."""
    return np.r_[prior[:3] / prior[:3].sum() * (1 - out), out]


def likelihood(work, snaps):
    """Of what he did after the tag, under each of the delays."""
    chance = min(0.95, work / 64)
    if True in snaps:
        quiet = snaps.index(True)
        return (
            chance * (1 - chance) ** np.maximum(0, quiet - DELAYS) * (quiet >= DELAYS)
        )
    return (1 - chance) ** np.maximum(0, len(snaps) - DELAYS)


def fit(found, prior):
    """The likeliest chance he is done, with announced players' delays otherwise."""
    tried = np.linspace(0.01, 0.99, 197)
    each = np.array([likelihood(*case) for case in found])
    return max(tried, key=lambda out: np.log(each @ chances(out, prior)).sum())


def again(work, snaps, weights):
    """The chance he gets the ball again."""
    return 1 - float(likelihood(work, [False] * len(snaps)) @ weights)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("history", type=Path)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--weeks", type=int, nargs="+", required=True)
    args = parser.parse_args()
    history = History(args.history, args.season)
    found = defaultdict(list)
    for week in args.weeks:
        games = list(schedule(args.season, week))
        with ThreadPoolExecutor(8) as threads:
            lists = threads.map(lambda game: read_list(args.directory, game[0]), games)
        for (_, _, clubs), plays in zip(games, lists, strict=True):
            found[week].extend(cases(history, plays, clubs, week))
    prior = parameters(2026)[0]["returns"][1]
    rows = [case for week in found.values() for case in week]
    played = np.array([any(snaps) for _, snaps in rows])
    print(len(rows), "tagged,", played.sum(), "got the ball again")
    if len(found) > 1:
        held = np.array(
            [
                (again(*case, prior), again(*case, chances(out, prior)))
                for week, those in found.items()
                for out in [
                    fit([c for w in found if w != week for c in found[w]], prior)
                ]
                for case in those
            ]
        )
        for name, chance in zip(
            ("as announced", "own, other weeks"), held.T, strict=True
        ):
            error = ((chance - played) ** 2).mean()
            print(f"{name}: expected {chance.mean():.3f}, Brier {error:.4f}")
    draw = np.random.default_rng(1)
    spread = [
        fit([rows[i] for i in draw.integers(len(rows), size=len(rows))], prior)
        for _ in range(200)
    ]
    out = fit(rows, prior)
    print("done for the game", out, "95%", np.percentile(spread, [2.5, 97.5]))
    print("chances", chances(out, prior).round(5))


if __name__ == "__main__":
    main()
