"""Replay the staleness check over one played week of the recorder's log, and
set each game's verdicts beside the pass in which its players visibly
absorbed it."""

import argparse
import bisect
import importlib.util
import json
import random
import sqlite3
import statistics
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).parent

SUMMARY = (
    "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={event}"
)
"""Each play carries a wall clock; the last one is the game's final whistle.
This host refuses the recorder's browser User-Agent and answers urllib's own."""

STEP = 30 * 60
"""Seconds between replayed verdicts."""

PASS_SIZE = 40
"""Changed rows in one poll that make it a pass rather than a few news edits."""

ABSORBING_SLOPE = 0.04
"""Projected points gained per point of surprise. Absorbing passes have run
0.04 to 0.37; a refinement of an absorbed game rarely reaches it."""

TARGETS = "58"
CARRIES = "23"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


recorder = load("recorder")
staleness = load("staleness")


@dataclass(frozen=True)
class Played:
    """One player's line from the played week."""

    team: int
    projected_points: float
    points: float
    projected: dict[str, float]
    """The pregame projection's stat components, keyed by ESPN stat id."""
    actual: dict[str, float]


@dataclass(frozen=True)
class Fixture:
    name: str
    teams: tuple[int, int]
    kickoff: float
    end: float | None


def final_whistle(event: int) -> float | None:
    with urllib.request.urlopen(SUMMARY.format(event=event), timeout=60) as response:
        summary = json.load(response)
    status = summary["header"]["competitions"][0]["status"]["type"]
    if not status.get("completed"):
        return None
    plays = [
        play
        for drive in (summary.get("drives") or {}).get("previous", [])
        for play in drive.get("plays", [])
        if play.get("wallclock")
    ]
    if not plays:
        return None
    last = max(play["wallclock"] for play in plays)
    return datetime.fromisoformat(last.replace("Z", "+00:00")).timestamp()


def fixtures(season: int, week: int) -> list[Fixture]:
    schedule = recorder.fetch(
        recorder.GAME + f"/seasons/{season}?view=proTeamSchedules_wl"
    )
    teams = schedule["settings"]["proTeams"]
    abbrev = {team["id"]: team["abbrev"] for team in teams}
    games: dict[int, Any] = {}
    for team in teams:
        for game in (team.get("proGamesByScoringPeriod") or {}).get(str(week), []):
            games[game["id"]] = game
    return sorted(
        (
            Fixture(
                name=f"{abbrev[g['awayProTeamId']]}@{abbrev[g['homeProTeamId']]}",
                teams=(g["awayProTeamId"], g["homeProTeamId"]),
                kickoff=g["date"] / 1000,
                end=final_whistle(event),
            )
            for event, g in games.items()
        ),
        key=lambda f: f.kickoff,
    )


def played(season: int, week: int, current: int) -> dict[int, Played]:
    """Each player's preserved pregame projection and result for `week`."""
    stat_id = f"11{season}{week}"
    fantasy_filter = {
        "players": {
            "filterStatsForTopScoringPeriodIds": {
                # The window counts games back from the latest, and a bye
                # in between takes a week without a game.
                "value": current - week + 2,
                "additionalValue": [stat_id],
            }
        }
    }
    payload = recorder.fetch(
        recorder.DEFAULTS.format(season=season)
        + f"?view=kona_player_info&scoringPeriodId={week}",
        {"X-Fantasy-Filter": json.dumps(fantasy_filter)},
    )
    out: dict[int, Played] = {}
    for entry in payload["players"]:
        player = entry["player"]
        stats = {s["id"]: s for s in player.get("stats") or ()}
        projection = stats.get(stat_id)
        result = next(
            (
                s
                for s in stats.values()
                if s["statSourceId"] == 0
                and s["statSplitTypeId"] == 1
                and s.get("scoringPeriodId") == week
                and s.get("stats")
            ),
            None,
        )
        if not projection or not projection.get("stats") or not result:
            continue
        out[player["id"]] = Played(
            team=result.get("proTeamId") or player["proTeamId"],
            projected_points=projection["appliedTotal"],
            points=result["appliedTotal"],
            projected=projection["stats"],
            actual=result["stats"],
        )
    return out


class Log:
    """The recorder's projections for the two weeks after the played one."""

    def __init__(self, path: str, season: int, week: int) -> None:
        self._rows: dict[tuple[int, int], list[tuple[float, Any, Any]]] = defaultdict(
            list
        )
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
            for seen_at, period, player, points, stats in connection.execute(
                "SELECT seen_at, scoring_period, player_id, points, stats"
                " FROM projections WHERE season = ? AND scoring_period IN (?, ?)"
                " ORDER BY rowid",
                (season, week + 1, week + 2),
            ):
                self._rows[(period, player)].append(
                    (seen_at, points, json.loads(stats) if stats else None)
                )
            self.polls = [
                at
                for (at,) in connection.execute(
                    "SELECT polled_at FROM polls WHERE season = ?"
                    " AND scoring_period = ? ORDER BY polled_at",
                    (season, week + 1),
                )
            ]
        self._times = {key: [r[0] for r in rows] for key, rows in self._rows.items()}
        self.weeks = (week + 1, week + 2)

    def at(self, period: int, player: int, when: float) -> tuple[Any, Any] | None:
        times = self._times.get((period, player), [])
        i = bisect.bisect_right(times, when) - 1
        if i < 0:
            return None
        _, points, stats = self._rows[(period, player)][i]
        return (points, stats) if points is not None else None

    def coming(self, player: int, when: float, stat: str) -> float | None:
        """A projected stat averaged over the coming weeks the player has a
        game in."""
        lines = [self.at(w, player, when) for w in self.weeks]
        values = [line[1].get(stat, 0.0) for line in lines if line and line[1]]
        return statistics.mean(values) if values else None

    def coming_points(self, player: int, when: float) -> float | None:
        for week in self.weeks:
            line = self.at(week, player, when)
            if line:
                return float(line[0])
        return None

    def passes(self, start: float, stop: float) -> list[float]:
        counts: dict[float, int] = defaultdict(int)
        for (period, _), rows in self._rows.items():
            if period == self.weeks[0]:
                for seen_at, _, _ in rows:
                    if start <= seen_at <= stop:
                        counts[seen_at] += 1
        return [at for at, n in sorted(counts.items()) if n >= PASS_SIZE]


def within_team(
    rows: list[tuple[int, float, float]],
) -> tuple[list[float], list[float]]:
    by_team: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for team, x, y in rows:
        by_team[team].append((x, y))
    xs: list[float] = []
    ys: list[float] = []
    for pairs in by_team.values():
        if len(pairs) < 3:
            continue
        mx = statistics.mean(x for x, _ in pairs)
        my = statistics.mean(y for _, y in pairs)
        xs += [x - mx for x, _ in pairs]
        ys += [y - my for _, y in pairs]
    return xs, ys


def absorbs(
    log: Log, players: dict[int, Played], fixture: Fixture, before: float, after: float
) -> bool:
    """Whether the game's players moved with their own surprise across a pass."""
    rows = []
    for player, line in players.items():
        if line.team not in fixture.teams:
            continue
        old, new = log.coming_points(player, before), log.coming_points(player, after)
        if old is not None and new is not None:
            rows.append((line.team, line.points - line.projected_points, new - old))
    xs, ys = within_team(rows)
    if len(xs) < 6 or not any(xs) or not any(ys):
        return False
    slope = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
    if slope < ABSORBING_SLOPE:
        return False

    def corr(values: list[float]) -> float:
        return sum(x * y for x, y in zip(xs, values))

    observed, rng = corr(ys), random.Random(0)
    shuffled = ys[:]
    exceed = 0
    for _ in range(300):
        rng.shuffle(shuffled)
        exceed += corr(shuffled) >= observed
    return (exceed + 1) / 301 < 0.05


def absorptions(
    log: Log,
    players: dict[int, Played],
    games: list[Fixture],
    start: float,
    stop: float,
) -> dict[str, float]:
    """The first pass after each game's final whistle in which its players
    visibly moved with their own results."""
    absorbed: dict[str, float] = {}
    for when in log.passes(start, stop):
        i = bisect.bisect_left(log.polls, when - 1)
        before = log.polls[i - 1] if i else when - 300
        for g in games:
            if (
                g.end
                and g.end < before
                and g.name not in absorbed
                and absorbs(log, players, g, before, when + 30)
            ):
                absorbed[g.name] = when

    return absorbed


def replayed(
    games: list[Fixture], players: dict[int, Played], log: Log, when: float
) -> list[Any]:
    """The week's games as a read at `when` would have shown them."""
    out = []
    for g in games:
        lines: dict[str, list[Any]] = {TARGETS: [], CARRIES: []}
        for player, line in players.items():
            if line.team not in g.teams:
                continue
            for stat, kept in lines.items():
                coming = log.coming(player, when, stat)
                if coming is not None:
                    kept.append(
                        staleness.Line(
                            line.team,
                            line.projected.get(stat, 0.0),
                            line.actual.get(stat, 0.0),
                            coming,
                        )
                    )
        ended = g.end if g.end is not None and g.end <= when else None
        out.append(
            staleness.Game(
                g.name, g.kickoff, ended, tuple(lines[TARGETS]), tuple(lines[CARRIES])
            )
        )
    return out


def label(when: float) -> str:
    return datetime.fromtimestamp(when).astimezone().strftime("%a %m-%d %I:%M %p %Z")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="the recorder's projections.sqlite3")
    parser.add_argument("week", type=int, help="the played week to replay")
    args = parser.parse_args()

    current = recorder.fetch(recorder.GAME)["currentSeason"]
    season = current["id"]
    games = fixtures(season, args.week)
    players = played(season, args.week, current["currentScoringPeriod"]["id"])
    log = Log(args.database, season, args.week)
    start = min(g.kickoff for g in games)
    stop = max(g.end or start for g in games) + 48 * 3600

    absorbed = absorptions(log, players, games, start, stop)

    fresh: dict[str, float] = {}
    settled: dict[str, float] = {}
    unclear = 0
    when = start
    while when <= stop:
        replay = replayed(games, players, log, when)
        for name, (state, _) in staleness.verdicts(replay, when).items():
            if next(g for g in games if g.name == name).kickoff > when:
                continue
            if state in ("likely fresh", "settled"):
                fresh.setdefault(name, when)
            if state == "settled":
                settled.setdefault(name, when)
            elif state == "unclear":
                unclear += 1
        when += STEP

    early = 0
    print(
        f"{'game':<9} {'final whistle':>24} {'absorbed in pass':>24}"
        f" {'first likely fresh':>24} {'settled':>24}"
    )
    for g in games:
        seen, called = absorbed.get(g.name), fresh.get(g.name)
        done = settled.get(g.name)
        note = ""
        if seen and called and called < seen - 60:
            early += 1
            note = "  EARLY"
        print(
            f"{g.name:<9} {label(g.end) if g.end else 'unfinished':>24}"
            f" {label(seen) if seen else 'none clear':>24}"
            f" {label(called) if called else 'never':>24}"
            f" {label(done) if done else 'never':>24}{note}"
        )
    print(f"\nlikely fresh before the game's absorbing pass: {early}")
    print(
        f"replayed verdicts left unclear: {unclear} (one per game every {STEP // 60} min)"
    )


if __name__ == "__main__":
    main()
