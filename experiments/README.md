# From shared NFL games to season odds

This checkout experiment connects the [joint NFL model](../tools/espn-projection-model/README.md#jointpy) to the season engine. It leaves the installed odds and tools unchanged. The benchmark needs the development environment from `just install`, including NumPy, and the projection archives and player IDs from the [evaluation suite](../tools/espn-projection-model/README.md#evaluatepy-and-comparepy).

## Run the comparison

From the repository root, with the archive directory in `data`, run

```bash
uv run python experiments/season_games.py "$data" --players "$data/players.csv" --runs 1000
```

The benchmark uses 2025 weeks 14 through 17, four consecutive weeks with complete projection coverage. It fits the model on 2018 through 2021. Twelve synthetic fantasy teams start even with one regular season matchup left. Six reach a three-round playoff. Each week the teams take turns selecting players by projection in a snake at each position. Everyone plays. The example uses the evaluation suite's partial PPR rules. It measures runtime and changes in simulated results. It does not measure accuracy against real fantasy leagues.

The table compares mean regular season points and title chances against the existing team score simulation. The last line compares two lineups for the last team, swapping its third receiver for the highest projected unclaimed receiver for week 14 only. The standard error measures sampling noise in the difference. Both lineups share every NFL draw.

## Run a supplied league

From Python in the development environment, use the same model and snapshots as the [standalone example](../tools/espn-projection-model/README.md#draw-a-game). Supply the ordinary season model's `SeasonReads` as `reads`, a lineup change as `Overrides` in `change`, and the full NFL snapshots by scoring week as `snapshots`.

```python
from fantasy_state.game_season import game_plan
from fantasy_engine.game_season import compare_scores, draw_scores, game_odds

games = {
    week: [model.prepare(snapshot) for snapshot in slate]
    for week, slate in snapshots.items()
}
base, changed = draw_scores(
    [game_plan(reads), game_plan(reads, change)], games, runs=1000, seed=3242
)
print(game_odds(base, detail=True))
print(compare_scores(changed, base, detail=True))
```

- Use the same projections for lineup decisions and NFL inputs. The fantasy rosters alone cannot supply the whole NFL roster. Give each NFL game a unique key, include every potential starter, and include players who have no projection with empty counters. Recorded stats count once, including those of a player who has left a game. Use zero regulation seconds with final counters for a finished game in an unsettled period.
- The state adapter uses league scoring, roster moves, availability, locks, lineup choices, and the league schedule. A simulated absence applies to both the NFL and fantasy rosters. Use another call with the same seed for a different NFL input or availability. A point override or a forced matchup probability cannot be translated into football stats. Neither is supported.
- Each `Scores.points[period, team]` is a vector of totals across the runs. Multiple scoring weeks in a period add together. To run in slices, pass `start` as the zero-based first run and `runs` as the slice length. The same game, seed, and run have the same draw regardless of slice or lineup. Pair only matching runs.
- Only statistics produced by the supplied forecast contribute to simulated scoring. With the joint model this excludes, among other things, defensive points and yards allowed, two-point conversions, and overtime. The simulator makes no compensation in fantasy points. Check scoring coverage before interpreting a comparison.
- Player scoring and regular season results run in arrays. Each distinct availability pattern on a roster uses the same lineup solver as the existing uncertain week. NFL events, tiebreakers, and playoff rounds still run individually. The benchmark clock for standings and the bracket covers the first plan only.
