# Projection history tools

Tools for an installation's projection history (`history.sqlite3`, ADR 0114): the one-time conversion that carried the standalone projection recorder's record into it, and two analyses of how ESPN's projections move after a game. Python standard library only.

## Converting the standalone record

The standalone projection recorder kept ESPN's projections from September 27, 2026 until its record was converted into an installation's history and it stopped. `convert.py` converts in two steps, so the second can run in the seconds an installation's recorder is stopped:

```bash
python3 convert.py record projections.sqlite3 history.sqlite3 converted.sqlite3
python3 convert.py append converted.sqlite3 history.sqlite3
```

`record` writes a new file with the history's schema, taken from `history.sqlite3`, holding the standalone record up to that history's first attempt:

- each poll as a template read, dated by its start and end, with the first week it read as its scope and the players it read as its entries;
- each projection change under its week, the season (`-1` in the standalone record) or the rest of the season (`0`), with its stat line exactly as kept, and a withdrawn projection as none;
- from October 3, when the record began keeping injury statuses, each player's status and the NFL team kept beside his latest projection change. A status unrecorded before then is unknown rather than none, so nothing about players is kept earlier.

Left out are the points, which the stat lines determine; the opponent ratings, which rebuild from ESPN's weekly results (`docs/research/espn-read-capability-matrix.md` §11.3); the first hours' 646 rows holding points without a stat line; and what the record never kept: names, positions, eligible slots, news times, ownership and failed reads, which begin with the installation's own reads.

`append` adds the history's attempts after the converted ones, numbered on from them, and drops a value that only repeats the last one kept for its key. The history's first read kept no row for a projection it saw as none, since its own history held nothing before it, so where the converted record still holds a line that read covered, `append` adds the none it saw. It refuses a history whose first attempt starts before the converted file's last one finished.

The result then takes the place of the installation's `history.sqlite3`, with its recorder stopped and the old file's `-wal` and `-shm` gone, and with the same owner and mode. The one conversion ran this way, right after a read, and the recorder was stopped for six seconds.

### A long record for a development installation

`--all` converts the whole record, whatever the history holds, into a file of public ESPN data and nothing from an installation. One is kept at `${XDG_DATA_HOME:-$HOME/.local/share}/agm/history-seed.sqlite3`. With the development installation stopped, a checkout starts from it with:

```bash
rm -f .run/state/history.sqlite3 .run/state/history.sqlite3-wal .run/state/history.sqlite3-shm
sqlite3 .run/state/history.sqlite3 ".restore ${XDG_DATA_HOME:-$HOME/.local/share}/agm/history-seed.sqlite3"
```

Its recorder then carries on as an installation does after downtime.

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
