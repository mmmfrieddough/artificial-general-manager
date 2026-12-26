"""Trace one injury through the same sample, checking against a fresh draw."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import replay_bank as bank
from fantasy_engine.game_season import ScoredBatch
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.playing_chance import Absence
from fantasy_state.game_season import game_plan
from replay_cost import TEAM, outcomes, report
from replay_fixture import fixture


def check(data, root, players):
    reads, keys = fixture(bank.prepare(data, players))
    baseline = game_plan(reads)
    receiver = next(
        c.player_id
        for c in baseline.weeks[0].rosters[TEAM]
        if 4 in c.slots and not c.locked
    )
    health = replace(reads.health[receiver], sits=1.0, absence=Absence.OUT)
    plan = game_plan(replace(reads, health=reads.health | {receiver: health}))
    nfl = bank.read(root, 0, keys)
    scored = ScoredBatch(nfl, plan.rules)
    original = scored.replay(baseline)
    samples = [outcomes(original)]
    sits = dict(bank.sits)
    print("receiver", receiver)
    availability = plan.availability
    for week, slate in bank.games.items():
        forecast = next(f for f in slate if receiver in f.positions)
        probability = availability[week][receiver]
        sits[week] = sits[week] | {receiver: probability}
        nfl = nfl.replace_game(week, forecast, sits=sits[week])
        print(week, probability)
        if week in (14, 17):
            partial = replace(
                plan,
                weeks=[
                    new if old.week <= week else old
                    for old, new in zip(baseline.weeks, plan.weeks, strict=True)
                ],
            )
            updated = ScoredBatch(nfl, plan.rules, previous=[scored])
            scores = updated.replay(partial)
            samples.append(outcomes(scores))
            print(
                "reused",
                sum(scored.points.get(g) is pts for g, pts in updated.points.items()),
            )
            print(
                "team scores changed",
                {
                    k: count
                    for k, v in scores.points.items()
                    if (count := int(np.count_nonzero(v != original.points[k])))
                },
            )
            fresh = draw_nfl(bank.games, runs=128, seed=bank.SEED, sits=sits)
            reference = ScoredBatch(fresh, plan.rules).replay(partial)
            for k, v in reference.points.items():
                np.testing.assert_array_equal(v, scores.points[k][:128])
    wins = (np.column_stack(samples) == TEAM).astype(float)
    report(wins)
    report(wins[:, 1:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--players", type=Path, required=True)
    args = parser.parse_args()
    check(args.data, args.root, args.players)
