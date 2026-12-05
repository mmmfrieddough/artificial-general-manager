"""Fit how far ESPN moves each projected stat for the weeks after a game, per
unit by which a player's result beat or missed the projection for it.

For each player of each week named, a stat's move is its projection for the
week after, read on the first poll after his game's final whistle and again
fourteen hours after the week's last game, once every batch has landed. The
rate is the least-squares slope through the origin of that move on the stat's
surprise, by position. It prints the rates as the engine's `RATES` takes them,
and each week's error held out of the fit beside the error of not adjusting.
"""

import argparse
import importlib.util
import statistics
import sys
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).parent

SETTLED_AFTER = 14 * 3600
"""Seconds after a week's last final whistle by which every batch seen had
landed: the Monday-night game was absorbed by 12:40 PM the next day."""

STATS = {
    "0": "PASS_ATTEMPTS",
    "1": "COMPLETIONS",
    "3": "PASSING_YARDS",
    "4": "PASSING_TOUCHDOWNS",
    "20": "INTERCEPTIONS",
    "23": "CARRIES",
    "24": "RUSHING_YARDS",
    "25": "RUSHING_TOUCHDOWNS",
    "58": "TARGETS",
    "53": "RECEPTIONS",
    "42": "RECEIVING_YARDS",
    "43": "RECEIVING_TOUCHDOWNS",
}
"""ESPN's stat id for each stat the engine names."""

POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE"}


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


backtest = load("backtest", HERE / "backtest.py")

type Sample = tuple[int, int, dict[str, float], dict[str, float]]
"""Week, position, each stat's surprise, and each stat's move."""


def samples(database: str, season: int, week: int, current: int) -> list[Sample]:
    games = backtest.fixtures(season, week)
    players = backtest.played(season, week, current)
    log = backtest.Log(database, season, week)
    ends = {team: g.end for g in games if g.end for team in g.teams}
    settled = max(ends.values()) + SETTLED_AFTER
    out = []
    for player, line in players.items():
        if line.position not in POSITIONS or line.team not in ends:
            continue
        snapshot = log.snapshot(ends[line.team])
        before = log.at(week + 1, player, snapshot) if snapshot else None
        after = log.at(week + 1, player, settled)
        if not before or not after or not before[1] or not after[1]:
            continue
        surprise = {
            s: line.actual.get(s, 0.0) - line.projected.get(s, 0.0) for s in STATS
        }
        move = {s: after[1].get(s, 0.0) - before[1].get(s, 0.0) for s in STATS}
        out.append((week, line.position, surprise, move))
    return out


def fit(data: list[Sample]) -> dict[int, dict[str, float]]:
    rates: dict[int, dict[str, float]] = {}
    for position in POSITIONS:
        kept = [d for d in data if d[1] == position]
        rates[position] = {}
        for s in STATS:
            xx = sum(d[2][s] ** 2 for d in kept)
            xy = sum(d[2][s] * d[3][s] for d in kept)
            rates[position][s] = xy / xx if xx else 0.0
    return rates


def miss(data: list[Sample], rates: dict[int, dict[str, float]] | None) -> float:
    """Median absolute miss over every stat moved, in units of the stat."""
    return statistics.median(
        abs(d[3][s] - (rates[d[1]][s] * d[2][s] if rates else 0.0))
        for d in data
        for s in STATS
        if d[3][s] or d[2][s]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "database",
        help="an installation's projection-history.sqlite3, a copy of one,"
        " or a standalone recorder's projections.sqlite3",
    )
    parser.add_argument("weeks", type=int, nargs="+", help="played weeks to fit on")
    args = parser.parse_args()
    current = backtest.fetch(backtest.GAME)["currentSeason"]
    season, now = current["id"], current["currentScoringPeriod"]["id"]
    data = [d for w in args.weeks for d in samples(args.database, season, w, now)]
    print(f"{len(data)} players over weeks {', '.join(map(str, args.weeks))}\n")
    rates = fit(data)
    print("RATES = {")
    for position, name in POSITIONS.items():
        print(f"    Position.{name}: {{")
        for s, stat in STATS.items():
            if rates[position][s]:
                print(f"        Stat.{stat}: {rates[position][s]:.3f},")
        print("    },")
    print("}\n")
    if len(args.weeks) > 1:
        for week in args.weeks:
            held = [d for d in data if d[0] == week]
            fitted = fit([d for d in data if d[0] != week])
            print(
                f"week {week} held out: median miss per stat moved"
                f" {miss(held, fitted):.3f}, against {miss(held, None):.3f} unadjusted"
            )


if __name__ == "__main__":
    main()
