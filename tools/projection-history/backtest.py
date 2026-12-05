"""Replay the freshness check over one played week of an installation's
projection history, and set each game's verdicts beside the pass in which its
players visibly absorbed it. The history's first read after each final whistle
stands in for that game's snapshot."""

import argparse
import bisect
import gzip
import importlib.util
import json
import random
import sqlite3
import statistics
import sys
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).parent

GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
DEFAULTS = GAME + "/seasons/{season}/segments/0/leaguedefaults/3"
"""ESPN's PPR league template, readable without logging in."""

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
)

SLOTS = {1: 0, 2: 2, 3: 4, 4: 6, 5: 17, 16: 16}
"""Each position's lineup slot, the other id a scoring override may name it by."""

SUMMARY = (
    "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={event}"
)
"""Each play carries a wall clock; the last one is the game's final whistle.
This host refuses the browser User-Agent `fetch` sends and answers urllib's own."""

STEP = 30 * 60
"""Seconds between replayed verdicts."""

PASS_SIZE = 40
"""Changed rows in one poll that make it a pass rather than a few news edits."""

ABSORBING_SLOPE = 0.04
"""Projected points gained per point of surprise. Absorbing passes have run
0.04 to 0.37; a refinement of an absorbed game rarely reaches it."""

TARGETS = "58"
CARRIES = "23"
KICKER = 5


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Dataclasses look their module up by name while they are built.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


freshness = load(
    "projection_freshness",
    HERE.parents[1]
    / "packages/fantasy-engine/src/fantasy_engine/projection_freshness.py",
)
scoring = load(
    "scoring", HERE.parents[1] / "packages/fantasy-engine/src/fantasy_engine/scoring.py"
)


def fetch(url: str, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def template_rules(season: int) -> dict[int, Any]:
    """The PPR template's scoring, which its projected stat lines are scored by."""
    settings = fetch(DEFAULTS.format(season=season) + "?view=mSettings")["settings"]
    return {
        item["statId"]: scoring.ScoringRule(
            item["points"],
            {int(slot): points for slot, points in item["pointsOverrides"].items()},
        )
        for item in settings["scoringSettings"]["scoringItems"]
    }


@dataclass(frozen=True)
class Played:
    """One player's line from the played week."""

    team: int
    position: int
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
    schedule = fetch(GAME + f"/seasons/{season}?view=proTeamSchedules_wl")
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
    payload = fetch(
        DEFAULTS.format(season=season)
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
            position=player["defaultPositionId"],
            projected_points=projection["appliedTotal"],
            points=result["appliedTotal"],
            projected=projection["stats"],
            actual=result["stats"],
        )
    return out


class Log:
    """The history's projections for the two weeks after the played one, each
    dated by the read that first saw it."""

    def __init__(
        self, path: str, season: int, week: int, rules: dict[int, Any]
    ) -> None:
        self._rows: dict[tuple[int, int], list[tuple[float, Any]]] = defaultdict(list)
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
            for seen_at, period, player, stats in connection.execute(
                "SELECT a.finished_at, p.week, p.player_id, p.stats"
                " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
                " WHERE p.season = ? AND p.split = 'week' AND p.week IN (?, ?)"
                " ORDER BY p.attempt_id, p.rowid",
                (season, week + 1, week + 2),
            ):
                self._rows[(period, player)].append(
                    (seen_at, json.loads(stats) if stats else None)
                )
            self.polls = [
                at
                for (at,) in connection.execute(
                    "SELECT finished_at FROM attempts WHERE source = 'template'"
                    " AND outcome = 'read' AND season = ?"
                    " AND json_extract(scope, '$.first_week') <= ?"
                    " ORDER BY finished_at",
                    (season, week + 1),
                )
            ]
        self._times = {key: [r[0] for r in rows] for key, rows in self._rows.items()}
        self.weeks = (week + 1, week + 2)
        self.rules = rules

    def at(self, period: int, player: int, when: float) -> dict[str, float] | None:
        times = self._times.get((period, player), [])
        i = bisect.bisect_right(times, when) - 1
        if i < 0:
            return None
        stats: dict[str, float] | None = self._rows[(period, player)][i][1]
        return stats

    def coming(self, player: int, when: float, stat: str) -> float | None:
        """A projected stat averaged over the coming weeks the player has a
        game in."""
        lines = [self.at(w, player, when) for w in self.weeks]
        values = [line.get(stat, 0.0) for line in lines if line]
        return statistics.mean(values) if values else None

    def coming_points(self, player: int, when: float, position: int) -> float | None:
        """The first coming week's projection, scored as the template scores
        it."""
        for week in self.weeks:
            stats = self.at(week, player, when)
            if stats:
                return float(
                    scoring.score(
                        {int(stat): value for stat, value in stats.items()},
                        self.rules,
                        position_ids=(position, SLOTS.get(position, position)),
                    )
                )
        return None

    def snapshot(self, end: float) -> float | None:
        """The first poll at or after a final whistle."""
        i = bisect.bisect_left(self.polls, end)
        return self.polls[i] if i < len(self.polls) else None

    def passes(self, start: float, stop: float) -> list[float]:
        counts: dict[float, int] = defaultdict(int)
        for (period, _), rows in self._rows.items():
            if period == self.weeks[0]:
                for seen_at, _ in rows:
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
        old = log.coming_points(player, before, line.position)
        new = log.coming_points(player, after, line.position)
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


def kickers_moved(
    games: list[Fixture],
    players: dict[int, Played],
    log: Log,
    start: float,
    stop: float,
) -> dict[str, float]:
    """The first pass after each game's final whistle by which every one of
    its kickers had moved since his snapshot."""
    moved: dict[str, float] = {}
    for when in log.passes(start, stop):
        for g in games:
            snapshot = log.snapshot(g.end) if g.end else None
            if g.name in moved or snapshot is None or snapshot >= when:
                continue
            kept = [
                (
                    log.coming_points(p, snapshot, KICKER),
                    log.coming_points(p, when + 30, KICKER),
                )
                for p, line in players.items()
                if line.team in g.teams and line.position == KICKER
            ]
            pairs = [(a, b) for a, b in kept if a is not None and b is not None]
            if pairs and all(abs(b - a) > 0.005 for a, b in pairs):
                moved[g.name] = when
    return moved


def replayed(
    games: list[Fixture],
    players: dict[int, Played],
    log: Log,
    when: float,
    snapshotted: set[str],
) -> list[Any]:
    """The week's games as a read at `when` would have shown them, with
    snapshots for the games in `snapshotted` once they were taken. Only what
    takes a snapshot knows a game's final whistle."""
    out = []
    for g in games:
        ended = g.end if g.end is not None and g.end <= when else None
        snapshot = log.snapshot(ended) if ended and g.name in snapshotted else None
        if snapshot is not None and snapshot > when:
            snapshot = None
        lines: dict[str, list[Any]] = {TARGETS: [], CARRIES: []}
        kickers = []
        for player, line in players.items():
            if line.team not in g.teams:
                continue
            for stat, kept in lines.items():
                coming = log.coming(player, when, stat)
                if coming is not None:
                    kept.append(
                        freshness.Line(
                            line.team,
                            line.projected.get(stat, 0.0),
                            line.actual.get(stat, 0.0),
                            coming,
                            log.coming(player, snapshot, stat) if snapshot else None,
                        )
                    )
            if snapshot and line.position == KICKER:
                then, now = (
                    log.coming_points(player, snapshot, KICKER),
                    log.coming_points(player, when, KICKER),
                )
                if then is not None and now is not None:
                    kickers.append(freshness.Kicker(then, now))
        out.append(
            freshness.Game(
                g.name,
                instant(g.kickoff),
                instant(ended) if snapshot else None,
                tuple(lines[TARGETS]),
                tuple(lines[CARRIES]),
                instant(snapshot) if snapshot else None,
                tuple(kickers),
            )
        )
    return out


def instant(when: float) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def label(when: float) -> str:
    return datetime.fromtimestamp(when).astimezone().strftime("%a %m-%d %I:%M %p %Z")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="an installation's history.sqlite3")
    parser.add_argument("week", type=int, help="the played week to replay")
    parser.add_argument(
        "--drop-snapshots",
        type=float,
        default=0.0,
        metavar="SHARE",
        help="the share of games, chosen at random, judged without a snapshot",
    )
    args = parser.parse_args()

    current = fetch(GAME)["currentSeason"]
    season = current["id"]
    games = fixtures(season, args.week)
    players = played(season, args.week, current["currentScoringPeriod"]["id"])
    log = Log(args.database, season, args.week, template_rules(season))
    start = min(g.kickoff for g in games)
    stop = max(g.end or start for g in games) + 48 * 3600
    names = [g.name for g in games]
    dropped = set(
        random.Random(0).sample(names, round(args.drop_snapshots * len(names)))
    )

    absorbed = absorptions(log, players, games, start, stop)
    moved = kickers_moved(games, players, log, start, stop)

    fresh: dict[str, float] = {}
    kicker_fresh: dict[str, float] = {}
    settled: float | None = None
    unclear = kicker_unclear = 0
    when = start
    while when <= stop:
        replay = replayed(games, players, log, when, set(names) - dropped)
        kickers = freshness.kicker_verdicts(replay, instant(when))
        for name, (state, _) in freshness.verdicts(replay, instant(when)).items():
            if next(g for g in games if g.name == name).kickoff > when:
                continue
            if state in ("likely fresh", "settled"):
                fresh.setdefault(name, when)
            if state == "settled" and settled is None:
                settled = when
            unclear += state == "unclear"
            if kickers[name][0] in ("likely fresh", "settled"):
                kicker_fresh.setdefault(name, when)
            kicker_unclear += kickers[name][0] == "unclear"
        when += STEP

    early = kicker_early = 0
    print(
        f"{'game':<9} {'final whistle':>24} {'absorbed in pass':>24}"
        f" {'first likely fresh':>24} {'kickers moved in pass':>24}"
        f" {'kickers likely fresh':>24}"
    )
    for g in games:
        seen, called = absorbed.get(g.name), fresh.get(g.name)
        kicked, kicker_called = moved.get(g.name), kicker_fresh.get(g.name)
        notes = [] if g.name in dropped else ["snapshot"]
        if seen and called and called < seen - 60:
            early += 1
            notes.append("EARLY")
        if kicked and kicker_called and kicker_called < kicked - 60:
            kicker_early += 1
            notes.append("KICKERS EARLY")
        print(
            f"{g.name:<9} {label(g.end) if g.end else 'unfinished':>24}"
            f" {label(seen) if seen else 'none clear':>24}"
            f" {label(called) if called else 'never':>24}"
            f" {label(kicked) if kicked else 'none clear':>24}"
            f" {label(kicker_called) if kicker_called else 'never':>24}"
            f"  {' '.join(notes)}"
        )
    print(f"\nsettled: {label(settled) if settled else 'never'}")
    print(f"likely fresh before the game's absorbing pass: {early}")
    print(f"kickers likely fresh before their own pass: {kicker_early}")
    print(
        f"replayed verdicts left unclear, one per game every {STEP // 60} min:"
        f" {unclear}, and {kicker_unclear} for kickers"
    )


if __name__ == "__main__":
    main()
