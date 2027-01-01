# From shared NFL games to season odds

The season benchmark uses the [play-by-play model](../tools/espn-projection-model/README.md#snapspy) by default. The [Joint replay model](../tools/espn-projection-model/README.md#jointpy) remains available for comparison. It leaves the installed odds and tools unchanged. The benchmark needs the development environment from `just install`, including NumPy, and the projection archives and player IDs from the [evaluation suite](../tools/espn-projection-model/README.md#evaluatepy-and-comparepy).

## Run the comparison

From the repository root, with the archive directory in `data`, run

```bash
uv run python experiments/season_games.py "$data" --runs 1000
uv run python experiments/season_games.py "$data" --model joint --players "$data/players.csv" --runs 1000
```

The benchmark uses 2025 weeks 14 through 17, four consecutive weeks with complete projection coverage. Both fits use 2018 through 2021. The play-by-play model can continue into overtime. Joint stops at the end of regulation. Use the evaluation suite for a comparison that stops both at regulation. Twelve synthetic fantasy teams start even with one regular season matchup left. Six reach a three-round playoff. Each week the teams take turns selecting players by projection in a snake at each position. Everyone plays. The example uses the evaluation suite's partial PPR rules. It measures runtime and changes in simulated results. It does not measure accuracy against real fantasy leagues.

The table compares mean regular season points and title chances against the existing team score simulation. The last line compares two lineups for the last team, swapping its third receiver for the highest projected unclaimed receiver for week 14 only. The standard error measures sampling noise in the difference. Both lineups share every NFL draw.

The timings separate NFL generation, league scoring, lineup selection, and the first season's standings and playoffs. The benchmark also replays a later lineup through the bracket, then refreshes one unchanged snapshot and checks that the original odds are identical. Sizes count the arrays alone. The compressed figure sums each NFL column compressed separately with zlib at level 1. It estimates storage before indexing and metadata.

## Replay costs with absences and refreshes

The replay study keeps its original Joint default. Add `--model snaps` to the `replay_bank.py` command to make a separate bank of play-by-play draws. Use a fresh output directory for each model. Each block has 256 fixed run slots. Asking for additional draws preserves every previous result, even when different players sit in each run.

[Background samples and season replay](../docs/research/season-replay.md) measures the full experimental fantasy path on a synthetic league, then checks an optimization for roster and lineup changes. Use the archive and players file above. Choose an empty scratch directory, with at least 1 GiB available. Reduce the worker count on smaller machines.

```bash
work=$(mktemp -d)
uv run python experiments/replay_bank.py "$data" --players "$data/players.csv" --output "$work/bank" --workers 8
uv run python experiments/replay_cost.py "$data" "$work/bank"
uv run python experiments/replay_news.py "$data" "$work/bank" --players "$data/players.csv"
```

The first command prints each slice's starting run, draw and write seconds, array and stored bytes, and elapsed seconds since launch. It writes one compressed NumPy file per game per slice. Use these files only with the same inputs and revision. The reader assumes this exact experiment's seed, slice size, and supplied game keys. The second command prints cumulative times, paired title differences and errors in percentage points, and the separate audit results. The third changes one receiver’s availability and verifies the affected scores against fresh draws.

The refresh calculation runs separately on a local recorder history containing the 2026 weekly template changes, player records, and NFL schedule. It opens the database read-only and prints aggregate counts, estimated time without a fresh sample, and queue delays.

```bash
uv run python experiments/refresh_load.py "$history"
```

## Run a supplied league

From Python in the development environment, use the same model and snapshots as the [standalone example](../tools/espn-projection-model/README.md#draw-a-game). Supply the ordinary season model's `SeasonReads` as `reads`, a lineup change as `Overrides` in `change`, and the full NFL snapshots by scoring week as `snapshots`.

```python
from fantasy_state.game_season import game_plan
from fantasy_engine.game_season import ScoredBatch, compare_scores, game_odds
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.nfl_model import SUPPLIED
from fantasy_engine.nfl_scoring import uncovered

games = {
    week: [model.prepare(snapshot) for snapshot in slate]
    for week, slate in snapshots.items()
}
plan = game_plan(reads)
print(uncovered(plan.rules, SUPPLIED))  # the league's scoring that no draw credits
nfl = draw_nfl(games, runs=1000, seed=3242, sits=plan.availability)
scored = ScoredBatch(nfl, plan.rules)
base = scored.replay(plan)
print(game_odds(base, detail=True))

# A new candidate can include players who were free agents in the first run.
changed = scored.replay(game_plan(reads, change))
print(compare_scores(changed, base, detail=True))
```

The NFL call also works on its own. Supply sit probabilities as `{week: {player_id: probability}}`, including teammates outside the fantasy rosters. The default is zero. The example gets those inputs from the state adapter. Read a player's final count as `nfl.weeks[week][key].count(player_id, stat_id)`, which also works out the categories that follow from his totals, such as a 300-yard game. It gives `None`, scored as zero, for one nobody recorded or drew. To use different league rules, make another `ScoredBatch` on the same NFL batch. For a single comparison, `draw_scores` still combines the stages.

## Refresh a game

With a new snapshot for the same week and game key, redraw on the original seed and run numbers. Passing `previous` reuses player scores for unchanged games under the same rules.

```python
updated = nfl.replace_game(week, model.prepare(snapshot))
latest = ScoredBatch(updated, plan.rules, previous=scored)
print(game_odds(latest.replay(plan)))
```

By default the game's sit probabilities carry over. To update them, pass the full replacement game's probabilities as `sits={player_id: probability}` and use a plan with matching availability. Rebuild the plan when locks or rosters change. This experiment holds future projections fixed, so replacing one game leaves the others valid.

- Use the same projections for lineup decisions and NFL inputs. The fantasy rosters alone cannot supply the whole NFL roster. Give each NFL game a unique key, include every potential starter, and include players who have no projection with empty counters. Recorded stats count once, including those of a player who has left a game. Use zero regulation seconds with final counters for a finished game in an unsettled period.
- The state adapter uses league scoring, roster moves, availability, locks, lineup choices, and the league schedule. A simulated absence applies to both the NFL and fantasy rosters. Use another call with the same seed for a different NFL input or availability. A point override or a forced matchup probability cannot be translated into football stats. Neither is supported.
- Each `Scores.points[period, team]` is a vector of totals across the runs. Multiple scoring weeks in a period add together. To run in slices, pass `start` as the zero-based first run and `runs` as the slice length. The same game, seed, and run have the same draw regardless of slice or lineup. Pair only matching runs.
- Only statistics produced by the supplied forecast contribute to simulated scoring. With the joint model this excludes, among other things, defensive points and yards allowed, two-point conversions, and overtime. The simulator makes no compensation in fantasy points. `uncovered` lists the league's categories a model leaves out, by position, before anything is drawn. Pass it that model's `SUPPLIED`, from `nfl_model` or `play_by_play`. Read it before interpreting a comparison. A category it does not list and that shows no count is one that did not happen.
- Player scoring and regular season results run in arrays. Each distinct availability pattern on a roster uses the same lineup solver as the existing uncertain week. NFL events, tiebreakers, and playoff rounds still run individually. The benchmark clock for standings and the bracket covers the first plan only.

## Keep a week's draws

`KeptWeek` in `fantasy_engine.kept_week` draws one week in blocks of 256 runs and redraws only a game whose input changed. This plays a recorded week on the shared runner's queue, in a temporary directory: a first answer, a longer sample, a changed game, a second change halfway through the first, and a restart. It compares every player's points on every run, and the result of a matchup between two synthetic lineups, with the same week drawn afresh, and exits with an error at any difference. Give it a copy of a recorder history that covers the week. `--at` picks the moment whose projections and injuries it reads.

```bash
uv run python experiments/kept_draws.py "$history" --week 16 --at 2026-12-24T04:00:00+00:00
```

## Replay a finished game on the matchup page

`replay_game.py` plays a finished NFL game again as one still to be played this week, so the live path can be watched without waiting for a kickoff. The old game's plays take the new game's clubs, and its busiest players become the ones projected for most at the same positions.

The recorder, the reference service, and the dashboard preview each run in a process of their own, as installed, on a copy of a checkout's state in a temporary directory. The recorder reads the league, the projections, the injuries, and everything else from ESPN as usual. Two things are not ESPN's: a local stand-in takes the place of its websocket, and the game's kickoff is moved to the moment the replay starts, which locks its players. The agent and its events are left out.

Run it from a checkout whose agent has recorded this week for a league (`just agent`). By default it takes the game the owner's matchup starts most players in.

```bash
uv run python experiments/replay_game.py 401873104 --speed 10
```

Open the address it prints, then press Enter to kick off. `--speed` divides the gaps between plays, which are cut to 45 seconds first, `--quarter 4` begins there, and `--as-game` names the game to play. For each play it prints the points and win chance the page shows, what the play did to the chance where that is given, and how long the page took to have them. The example ends 39 to 38, with nine touchdowns, three interceptions, and two lost fumbles. `401873113` goes to overtime.

What it cannot show:

- **ESPN's timing.** The score follows each play by two seconds and the stat lines by six, before the speed.
- **ESPN's stat lines.** They are rebuilt from the plays, so yards can be off on a fumble or a lateral, and a defense's yards allowed are approximate.
- **A full slate.** One game is played. The rest of the week waits for its kickoffs.
- **ESPN's own totals.** ESPN has scored nothing for this game, so just after each regular read, every five minutes, the page can show its zero until the odds catch up.

## Reuse study

[Sampling results and scope](../docs/research/season-sampling.md) describe the fixed four-week benchmark and the separate held-out live pairs. Run from the repository root with a fresh directory outside the checkout for intermediate player scores and block estimates. The full study uses 32 files of 4,096 seasons each, about 430 MiB total. The worker count changes elapsed time only. Lower it on smaller machines.

```bash
work=$(mktemp -d)
uv run python experiments/reuse_draws.py "$data" --players "$data/players.csv" --output "$work" --workers 8
uv run python experiments/reuse.py "$data" "$work" --workers 2
uv run python experiments/reuse_report.py "$work"
uv run python experiments/reuse_live.py "$data" --players "$data/players.csv"
```

The first command reports the batch index, generation and scoring seconds, and cumulative elapsed seconds. The second reports seconds per batch for one direct replay, one replay with playoff averaging, three extra whole-week passes, three extra game passes with averaging (crossed), and twelve further game passes. Its standings shortcut applies only to this fixture. The third prints sampling variation, independent selection checks, and screening diagnostics. The live experiment uses the same archives and needs no intermediate files.
