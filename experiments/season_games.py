"""Benchmark the two season simulations on the same synthetic fantasy league."""

import argparse
import sys
import zlib
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from fantasy_engine.game_season import (
    GameSeason,
    ScoredBatch,
    Week,
    compare_scores,
    game_odds,
)
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.nfl_model import Model, Snapshot
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.position import Position
from fantasy_engine.scoring import ScoringRule, score
from fantasy_engine.season_odds import (
    POINTS_FOR,
    Fixture,
    Season,
    lineup_score,
    season_odds,
)
from fantasy_engine.uncertain_week import Candidate
from fantasy_engine.win_chance import Starter
from fantasy_state.engine_terms import POSITIONS

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "tools/espn-projection-model")
)
from game_cases import player_ids
from joint import fit
from model import DST, QB, RB, TE, WR, K
from model import Season as Archive
from replay import prepared, usable
from scorecard import PPR

SEATS = {QB: 1, RB: 2, WR: 3, TE: 1, K: 1, DST: 1}
RULES = {stat: ScoringRule(weight) for stat, weight in PPR.items()}


def slates(data):
    archive = Archive(data / "2025.json.gz")
    clubs = prepared(archive)
    schedule = {}
    for week in range(14, 18):
        schedule[week] = []
        for (home, w), (away, side, _) in sorted(archive.game.items()):
            if w != week or side != 1:
                continue
            sides = (clubs[home, w], clubs[away, w])
            if not all(map(usable, sides)):
                raise ValueError(f"incomplete projections for {week}/{home}/{away}")
            positions = {p: archive.pos(p) for team in sides for p in team}
            snap = Snapshot(
                f"2025/{week}/{home}/{away}",
                sides,
                positions,
                None,
                None,
                (0, 0),
                ({}, {}),
            )
            schedule[week].append((home, away, snap))
    return archive, schedule


def forecast(model, snap, week):
    if model is None:
        return Forecast(snap, season=2025, week=week)
    return model.prepare(snap)


def league(data, model):
    archive, schedule = slates(data)
    weeks = []
    games = {}
    teams = list(range(1, 13))
    scores = {}
    for week, slate in schedule.items():
        games[week] = []
        by_position = {pos: [] for pos in SEATS}
        for home, away, snap in slate:
            sides, positions = snap.sides, snap.positions
            games[week].append(forecast(model, snap, week))
            for club, opponent, lines in (
                (home, away, sides[0]),
                (away, home, sides[1]),
            ):
                for pid, stats in lines.items():
                    pos = positions[pid]
                    if pos in SEATS:
                        projection = score(stats, RULES, position_ids=(pos,))
                        starter = Starter(
                            POSITIONS[pos], projection, club=club, facing=opponent
                        )
                        by_position[pos].append(
                            Candidate(pid, frozenset({pos}), starter, 0)
                        )
        # Deal the highest projected players by position in a snake each week.
        rosters = {team: [] for team in teams}
        for pos, count in SEATS.items():
            ranked = sorted(
                by_position[pos], key=lambda c: (-c.starter.projection, c.player_id)
            )
            for i in range(count):
                for team, player in zip(
                    teams if i % 2 == 0 else reversed(teams),
                    ranked[i * len(teams) : (i + 1) * len(teams)],
                    strict=True,
                ):
                    rosters[team].append(player)
            if week == 14 and pos == WR:
                spare = ranked[count * len(teams)]
        weeks.append(Week(week, week, rosters))
        for team, roster in rosters.items():
            scores[week, team] = lineup_score([p.starter for p in roster])
    season = Season(
        divisions=dict.fromkeys(teams, 0),
        played=(),
        to_play=[Fixture(14, t, t + 1) for t in teams[::2]],
        playoff_periods=(15, 16, 17),
        scores=scores,
        playoff_teams=6,
        tiebreaker=POINTS_FOR,
        reseed=False,
    )
    plan = GameSeason(season, weeks, SEATS, RULES)
    last = teams[-1]
    first = weeks[0]
    roster = list(first.rosters[last])
    old = next(c for c in reversed(roster) if c.starter.position == Position.WR)
    roster[roster.index(old)] = spare
    new_week = replace(first, rosters={**first.rosters, last: roster})
    new_score = lineup_score([p.starter for p in roster])
    new_season = replace(season, scores={**scores, (14, last): new_score})
    alternative = replace(plan, season=new_season, weeks=[new_week, *weeks[1:]])
    print(
        f"Team {last} week 14: {archive.name(old.player_id)} or {archive.name(spare.player_id)}"
    )
    return plan, alternative, games


def storage(scored):
    """Payload size without container or indexing overhead."""
    raw = compressed = points = 0
    for game, players in scored.points.items():
        for column in game.arrays():
            raw += column.nbytes
            compressed += len(zlib.compress(column, level=1))
        points += sum(v.nbytes for v in players.values())
    mib = 1024**2
    print(
        f"NFL arrays {raw / mib:.2f} MiB ({compressed / mib:.2f} MiB compressed), "
        f"player scores {points / mib:.2f} MiB"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--model", choices=("snaps", "joint"), default="snaps")
    parser.add_argument("--players", type=Path, help="player IDs for the Joint fit")
    parser.add_argument("--runs", type=int, default=1000)
    args = parser.parse_args()
    if args.model == "joint" and not args.players:
        parser.error("--model joint requires --players")
    print("NFL model", args.model)
    before = perf_counter()
    model = (
        Model(fit(args.data, player_ids(args.players)))
        if args.model == "joint"
        else None
    )
    plan, alternative, games = league(args.data, model)
    prepared = perf_counter()
    original = season_odds(plan.season, runs=args.runs, seed=3242, detail=True)
    start = perf_counter()
    nfl = draw_nfl(games, runs=args.runs, seed=3242)
    drawn = perf_counter()
    scored = ScoredBatch(nfl, plan.rules)
    ready = perf_counter()
    draws = scored.replay(plan)
    seated = perf_counter()
    joint = game_odds(draws, detail=True)
    end = perf_counter()
    other = scored.replay(alternative)
    game_odds(other, detail=True)
    replayed = perf_counter()

    week = min(games)
    updated = nfl.replace_game(week, games[week][0])
    refreshed = perf_counter()
    again = ScoredBatch(updated, plan.rules, previous=[scored]).replay(plan)
    if game_odds(again, detail=True) != joint:
        raise AssertionError("refreshing the same snapshot changed the odds")
    checked = perf_counter()
    paired = compare_scores(draws, other)
    swapped = season_odds(alternative.season, runs=args.runs, seed=3242)
    print(f"{args.runs} seasons, {sum(map(len, games.values()))} NFL games per season")
    print(
        f"Setup {prepared - before:.3f}s, original {start - prepared:.3f}s, "
        f"NFL {drawn - start:.3f}s, scoring {ready - drawn:.3f}s, "
        f"lineups {seated - ready:.3f}s, standings and bracket {end - seated:.3f}s"
    )
    print(
        f"Another lineup through the bracket {replayed - end:.3f}s, "
        f"one game redraw {refreshed - replayed:.3f}s, "
        f"rescore and replay {checked - refreshed:.3f}s"
    )
    storage(scored)
    print(f"team    old points   {args.model} points   old title   {args.model} title")
    for old, new in zip(original.teams, joint.teams, strict=True):
        print(
            f"{old.team_id:4}    {old.points_for:10.2f}   {new.points_for:12.2f}   {old.title:9.2%}   {new.title:11.2%}"
        )
    print(
        f"Title change on adding the waiver WR (percentage points): original {100 * (swapped.teams[-1].title - original.teams[-1].title):+.3f}, {args.model} {100 * (paired.second[-1].title - paired.first[-1].title):+.3f}, paired standard error {100 * paired.errors[-1].title:.3f}"
    )


if __name__ == "__main__":
    main()
