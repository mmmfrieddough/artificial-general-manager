# Projection recorder

Every installation records when ESPN changes each player's weekly projections,
for the current scoring period and every one after it, their season and
rest-of-season projections, and their injury status, every five minutes, in one
read. The recorder is `services/fantasy-recorder`, started and supervised with
the rest of the installation, the development installation `just agent` runs
included; ADR 0114 is why. The scripts here read its record.

It reads ESPN's PPR league template, which serves the same projections as a
league scored the same way, and the current season and week from the game
endpoint; neither needs a login. Opponent ratings come only from a league, read
as one of its members, so they are recorded once the installation is bound to
a league, with its credentials. Any league serves for when the ratings change,
whatever its scoring. `docs/research/espn-read-capability-matrix.md` §4.4 and
§11.10 have the observations.

## Reading the record

The recorder writes `projection-history.sqlite3` in the installation's state
directory: `~/.local/state/agm` of the user a dedicated host runs it as,
`<prefix>/state` for an installation the launcher runs on a machine of its
own, and `.run/state` in a checkout that runs `just agent`. `AGM_STATE_DIR`
moves the directory and `AGM_PROJECTION_HISTORY_DB` names another file.

The scripts are Python standard library only, take that file as their first
argument, and open it read-only, so they can read a running installation's file
in place. From another machine, take a copy with SQLite's backup, which stays
consistent while the recorder writes:

```bash
ssh <host> 'sqlite3 <state dir>/projection-history.sqlite3 ".backup /tmp/projection-history.sqlite3"'
scp <host>:/tmp/projection-history.sqlite3 .
ssh <host> rm /tmp/projection-history.sqlite3
```

A `projections.sqlite3` the standalone recorder kept before the recorder moved
into the installation has the same tables and reads the same way. An
installation adopts one with its recorder stopped, restoring it into the
history through SQLite as the installation's user rather than copying the file
over it, then starting the recorder again, which continues the record (ADR
0114):

```bash
sqlite3 <state dir>/projection-history.sqlite3 ".restore <record>"
```

A copied file would be read together with whatever write-ahead log the
previous file left beside it. Compare the record's row counts after the first
poll before stopping whatever kept it.

## What it records

- `polls`: a row for each period recorded, every poll, with the time and how
  many players the read returned. A gap in these is time nothing was observed.
- `projections`: a row only where a player's projection for a week differs
  from the last one kept, in its points or any projected stat. `points` is null
  where ESPN withdrew a projection; a player never projected gets no row.
  `stats` is the projection's stat components as JSON, keyed by ESPN stat id
  (`23` carries, `58` targets, `53` receptions), and `pro_team_id` is the
  player's NFL team at that read. A team change alone adds no row. Scoring
  period `-1` is the season projection, `statSplitTypeId` 0, the total of the
  weekly projections for the weeks still to come, and period `0` is ESPN's
  rest-of-season record, `statSplitTypeId` 2, which ESPN has left unchanged
  for weeks at a time.
- `statuses`: a row only where a player's `injuryStatus` differs from the last
  one kept, such as `QUESTIONABLE` or `OUT`; null where ESPN carries none.
- `ratings`: once the installation is bound to a league, that league's
  `positionAgainstOpponent` block as JSON, for the current week, kept wherever
  it differs from the last one kept for that week. ESPN answers the same block
  whichever week is asked for.
- `ratings_polls`: a row for every ratings read that succeeded, so unchanged
  ratings are told apart from ratings that were not read.

A change row stamped `seen_at` happened after the latest poll of the same week
before it:

```sql
SELECT p.*, (SELECT MAX(q.polled_at) FROM polls q
              WHERE q.season = p.season AND q.scoring_period = p.scoring_period
                AND q.polled_at < p.seen_at) AS not_before
FROM projections p;
```

## Whether a projection has absorbed its game

The engine's `projection_freshness` module decides whether each game's
players' coming-week projections already account for that game, and the
agent's ESPN tools report it. Given a snapshot of the coming weeks read within
an hour of a game's final whistle, it asks whether each player's share of his
team's targets and carries has moved since then in line with how far his own
share beat his projected one; until ESPN absorbs the game those shares barely
move. Without one, it falls back on a single read: whether the coming weeks'
shares follow the shares each player was projected and actually saw. ESPN
absorbs every game already over when it runs a batch, so the verdict places
one cut between kickoffs that best explains every game's evidence at once,
whichever source each game's evidence came from.

`backtest.py` loads that module from its place in the repository and replays its
verdicts every half hour over one played week of the recorder's log, beside the
first pass in which each game's players visibly moved with their own results and
the first by which its kickers had moved. The log's first poll after each final
whistle stands in for the game's snapshot, and `--drop-snapshots` judges a share
of games, chosen at random, without one, and without its final whistle, as the
agent's tools judge a game the events service did not see end. It reads the
schedule, each game's final whistle and the week's results from ESPN, so it
needs the network but no login:

```bash
python3 backtest.py projection-history.sqlite3 5
python3 backtest.py projection-history.sqlite3 5 --drop-snapshots 0.5
```

## How far a game moves the weeks after it

`fit_update_rates.py` fits the share of each stat's surprise by which ESPN
moved a later week's projection once it took the game in, by position, and
prints them as the engine's `RATES` in `projection_update` takes them, with
each week's error held out of the fit. It reads what `backtest.py` reads:

```bash
python3 fit_update_rates.py projection-history.sqlite3 3 4 5
```
