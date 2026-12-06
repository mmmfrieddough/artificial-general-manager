# Projection history tools

Two analyses of how ESPN's projections move after a game, run over an installation's projection history (`history.sqlite3`, ADR 0114). Python standard library only.

## Whether a projection has absorbed its game

The engine's `projection_freshness` module decides whether each game's players' coming-week projections already account for that game, and the agent's ESPN tools report it. Given a snapshot of the coming weeks read within an hour of a game's final whistle, it asks whether each player's share of his team's targets and carries has moved since then in line with how far his own share beat his projected one; until ESPN absorbs the game those shares barely move. Without one, it falls back on a single read: whether the coming weeks' shares follow the shares each player was projected and actually saw. ESPN absorbs every game already over when it runs a batch, so the verdict places one cut between kickoffs that best explains every game's evidence at once, whichever source each game's evidence came from.

`backtest.py` loads that module from its place in the repository and replays its verdicts every half hour over one played week of the history, beside the first pass in which each game's players visibly moved with their own results and the first by which its kickers had moved. The history's first read after each final whistle stands in for the game's snapshot, and `--drop-snapshots` judges a share of games, chosen at random, without one, and without its final whistle, as the agent's tools judge a game the events service did not see end. It reads the schedule, each game's final whistle, the week's results and the template's scoring, which turns each recorded stat line into points, from ESPN, so it needs the network but no login:

```bash
python3 backtest.py history.sqlite3 5
python3 backtest.py history.sqlite3 5 --drop-snapshots 0.5
```

## How far a game moves the weeks after it

`fit_update_rates.py` fits the share of each stat's surprise by which ESPN moved a later week's projection once it took the game in, by position, and prints them as the engine's `RATES` in `projection_update` takes them, with each week's error held out of the fit. It reads what `backtest.py` reads:

```bash
python3 fit_update_rates.py history.sqlite3 3 4 5
```
