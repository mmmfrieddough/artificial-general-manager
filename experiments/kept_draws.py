"""Play one recorded NFL week on the shared runner as games change, and compare
every answer with one drawn afresh."""

import argparse
import hashlib
import os
import resource
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from fantasy_data.game_inputs import game_inputs
from fantasy_engine import Fixture, Position, Season, Starter, TeamScore
from fantasy_engine.game_season import GameSeason, Week
from fantasy_engine.kept_week import KeptWeek
from fantasy_engine.nfl_model import Snapshot, State
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.scoring import ScoringRule, score
from fantasy_engine.season_odds import TIEBREAKERS
from fantasy_engine.uncertain_week import Candidate
from fantasy_state import (
    MODEL_RUNS_PATH_VARIABLE,
    game_model_version,
    runner,
    week_runner,
)
from fantasy_state.history import open_history_store

POINTS = {3: 0.04, 4: 4, 20: -2, 24: 0.1, 25: 6, 42: 0.1, 43: 6, 53: 0.5, 72: -2}
POINTS |= {77: 4, 80: 3, 86: 1, 198: 5, 201: 6}  # kicking
POINTS |= {95: 2, 96: 2, 99: 1, 89: 5, 90: 4, 91: 3, 92: 1, 123: -1, 124: -3, 125: -5}
RULES = {stat: ScoringRule(points) for stat, points in POINTS.items()}
SEATS = {1: 1, 2: 2, 3: 2, 4: 1, 5: 1, 16: 1}
PLACES = dict(zip(SEATS, Position, strict=True))
SEED = 935


class PlayedWeek:
    """The matchup of two lineups. Its state is the seconds left in each game that
    has started."""

    def __init__(self, inputs, season, week):
        self.inputs = {str(one.game.game_id): one for one in inputs}
        self.week = week
        self.kept = KeptWeek(
            week,
            seed=SEED,
            prepare=lambda snapshot: Forecast(snapshot, season=season, week=week),
        )
        self.rosters = self.draft()

    def version(self):
        return game_model_version()

    def draft(self):
        """Two teams take turns picking the highest projection, with one spare for
        each seat."""
        players = sorted(
            (
                (
                    score(line, RULES, position_ids=(one.positions[pid],)),
                    pid,
                    one.positions[pid],
                )
                for one in self.inputs.values()
                for side in one.sides
                for pid, line in side.items()
                if one.sits[pid] < 1
            ),
            reverse=True,
        )
        rosters = {1: [], 2: []}
        for slot, seats in SEATS.items():
            best = [one for one in players if one[2] == slot][: 4 * seats]
            for i, (points, pid, _) in enumerate(best):
                rosters[1 + i % 2].append((pid, slot, points))
        return rosters

    def snapshot(self, key, seconds):
        one = self.inputs[key]
        if seconds is None:
            none = ({}, {})
            return Snapshot(key, one.sides, one.positions, None, None, (0, 0), none)
        played = 1 - seconds / 3600
        recorded = tuple(
            {p: {k: int(v * played) for k, v in line.items()} for p, line in s.items()}
            for s in one.sides
        )
        state = State(seconds, 3, 70, 1, 10, 3, 3)
        return Snapshot(key, one.sides, one.positions, state, 0, (10, 7), recorded)

    def plan(self, sits):
        rosters = {
            team: [
                Candidate(
                    pid, frozenset({slot}), Starter(PLACES[slot], points), sits[pid]
                )
                for pid, slot, points in roster
            ]
            for team, roster in self.rosters.items()
        }
        unplayed = {(1, team): TeamScore(0, 0) for team in rosters}
        season = Season(
            {1: 0, 2: 0}, [], [Fixture(1, 1, 2)], [], unplayed, 1, TIEBREAKERS[0], False
        )
        return GameSeason(season, [Week(self.week, 1, rosters, sits)], SEATS, RULES)

    def advance(self, state, *, seed, done, saved, runs, deadline):
        started = state["left"]
        sits = {
            pid: float(chance == 1) if key in started else chance
            for key, one in self.inputs.items()
            for pid, chance in one.sits.items()
        }
        games = {key: self.snapshot(key, started.get(key)) for key in self.inputs}
        self.kept.update(games, sits=sits, rules=RULES)
        self.kept.draw(done, runs, deadline=deadline)
        plan = self.plan(sits)
        wins, every = saved or (0.0, "")
        for block in self.kept.ready(done):
            if done >= runs:
                break
            scores = block.replay(plan).points
            home, away = scores[1, 1], scores[1, 2]
            wins += float(((home > away) + 0.5 * (home == away)).sum())
            digest = hashlib.sha256(every.encode())
            players = {p: v for game in block.points.values() for p, v in game.items()}
            for player, points in sorted(players.items()):
                digest.update(b"%d" % player + points.tobytes())
            every = digest.hexdigest()
            done += BLOCK
        return done, (wins, every), {"wins": wins, "every player": every}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path, help="a copy of a recorder's history")
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--week", type=int, required=True)
    parser.add_argument("--at", type=datetime.fromisoformat, required=True)
    parser.add_argument("--runs", type=int, default=4000)
    args = parser.parse_args()

    inputs = [
        one
        for one in game_inputs(
            open_history_store(args.history),
            season=args.season,
            week=args.week,
            now=args.at,
        )
        if one.incomplete is None
    ]

    def new():
        return PlayedWeek(inputs, args.season, args.week)

    played = new()
    first, second = list(played.inputs)[:2]
    empty = memory()

    def submit(left, version):
        week_runner.submit(
            week_runner.week_kind(played),
            {"left": left},
            season=args.season,
            league=1,
            period=args.week,
            state_at=datetime.fromtimestamp(version, UTC),
            runs=1000,
            refined=args.runs,
        )

    def work(until=args.runs, deadline=None):
        """Take slices until the newest state has `until` runs. A deadline already
        past stops each slice at one game."""
        kind = week_runner.week_kind(played)
        slices, before = 0, perf_counter()
        while (now := week_runner.latest(args.season, 1, args.week)).runs < until:
            if now.failure or not runner.work([kind], deadline=deadline):
                sys.exit(f"stopped at {now}")
            slices += 1
        return now.finished, slices, perf_counter() - before

    def report(name, left, found, slices, seconds):
        runs, _, fresh = new().advance(
            {"left": left},
            seed=SEED,
            done=0,
            saved=None,
            runs=found.runs,
            deadline=float("inf"),
        )
        same = found.runs == runs and found.result == fresh
        print(
            f"{name:<34}{slices:>4} slices {seconds:6.2f} s  {found.runs:,} runs  "
            f"wins {found.result['wins'] / found.runs:.2%}  "
            f"{'same as drawn afresh' if same else 'DIFFERENT'}"
        )
        if not same:
            sys.exit(1)

    print(f"{len(inputs)} games, model {played.version()}")
    submit({}, 1)
    answered, extended = work(1000), work()
    held = memory()
    print(f"peak memory {empty:.0f} MB before drawing, {held:.0f} MB after")
    report("every game, first answer", {}, *answered)
    report("extended", {}, *extended)

    submit(left := {first: 1795}, 2)
    report("one game changes", left, *work())

    submit({first: 1500}, 3)
    _, slices, seconds = work(2000, deadline=0)
    submit(left := {first: 1500, second: 3000}, 4)
    found, more, longer = work()
    report("another changes halfway", left, found, slices + more, seconds + longer)

    submit(left := {first: 1200, second: 3000}, 5)
    _, slices, seconds = work(2000, deadline=0)
    played = new()
    found, more, longer = work()
    report("restarted halfway", left, found, slices + more, seconds + longer)


def memory():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1e6 if sys.platform == "darwin" else 1e3)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as scratch:
        os.environ[MODEL_RUNS_PATH_VARIABLE] = str(Path(scratch) / "runs.sqlite3")
        main()
