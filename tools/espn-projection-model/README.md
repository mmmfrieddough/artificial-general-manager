# ESPN projection model

The arithmetic behind ESPN's weekly projections, as recovered from the 2026
projection recorder log, with the inversion that reads its inputs back out of
recorded lines, and two checks a later season runs to see whether the model
still holds. It supplies the evidence for
`docs/research/espn-projection-model.md`, and the 2027 re-check (#616) runs it
once the season starts.

```bash
python3 fetch.py 2026 season-2026.json.gz
python3 skeleton.py season-2026.json.gz
python3 regenerate.py history.sqlite3 season-2026.json.gz
python3 regenerate.py history.sqlite3 season-2026.json.gz --holdout
python3 regenerate.py history.sqlite3 season-2026.json.gz --moments quiet
```

Python standard library only, except the game model's scripts below, which
import shared code from `fantasy-engine` and run through `uv run`. `fetch.py` reads ESPN without credentials and
writes the season file the other two read; `regenerate.py` also reads a
projection history, opened read-only: one holding a season's weekly projection
log, such as an installation's `history.sqlite3`. The 2026 log behind the
results below is not published. Each regeneration run over the 2026 log takes
about fifteen seconds; the fetch, a few.

- `model.py`: the model (`project_week`), the inversion (`invert`), and the
  least squares they need. Not run on its own.
- `regenerate.py`: rebuilds recorded snapshots from their own inputs and scores
  every stat against the published line.
- `skeleton.py`: runs stored weekly lines of any season through the 2026
  formulas one stored week's lines can test.
- `fetch.py`: downloads a season's players, schedule and stored weekly lines.

## Inputs, and where each comes from

| Input | Source | Read by |
|---|---|---|
| Every change to a weekly projection, with its stat components and time | a projection history's `projections` table: the season's weekly rows in the order the history kept them, each dated by the read in `attempts` that first saw it | `regenerate.py` |
| Each player's club | the history's `players` table: the club kept with him as of each change, or the first one kept for a change before the history kept any (October 3 in the 2026 log) | `regenerate.py` |
| Player names and positions | ESPN's PPR league template's player pool, `lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}/segments/0/leaguedefaults/3?view=kona_player_info`, filtered to free agents, waivers and rostered players | both |
| Stored weekly lines with every stat | the same read: each player's lines with `statSplitTypeId` 1, source 0 the result and 1 the projection as it last stood | `skeleton.py` |
| Clubs, abbreviations, schedule, kickoffs, home and away | `.../seasons/{season}?view=proTeamSchedules_wl` | both |
| Neutral sites | each regular-season week's scoreboard, `site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={season}&seasontype=2&week={week}`, by `neutralSite` and the game's event id | `regenerate.py` |

The history holds no schedule, and its 2026 log no names or positions, which is
why the season file exists. A fetch is one pool read, one schedule read and one
scoreboard per week, sent with urllib's own User-Agent, no cookies and no league
or member identifier; the scoreboard host refuses some User-Agent strings and
answers that one. Times print at a fixed UTC-5 labelled EST all season, as the
analysis printed them.

## regenerate.py

A snapshot is every live line at one moment, rebuilt from the log; a change with
no stat line withdraws its line. The history keeps stat lines rather than
points, so each line's points are scored by the PPR template's rules; on the
standalone recorder's database, which kept both, they agree within 1.7e-8 on
all 303,159 lines. `--moments full`, the default, takes
one 90 seconds after each full pass: a run of changes to the weeks after the one
in progress, no more than ten minutes apart, that rewrites 30 or more kickers
and 30 or more D/ST lines. `--moments quiet` takes Sunday and Wednesday at 04:00
AM EST, and the end of the log. `--weeks 5-7,9-12` keeps the moments while those
weeks were in progress, the week in progress being the latest whose first game
had kicked off. `--until` reads the log only through a time, ISO 8601 with its
offset or Unix seconds, which reproduces a run on an older copy of the history.

For each snapshot it inverts the lines of the weeks after the one in progress
into the model's inputs, rebuilds those weeks with `project_week`, and sets
every rebuilt stat against the published one. The target and carry shares
(typed), and pass attempts, sacks, interceptions, club passing yards, return
yards, stat 45, stat 210 and the D/ST's per-play rates and return totals (no
formula found), are read from the week being rebuilt; those stats are marked
`(input)` and not counted. With `--holdout` the constants come from two later
weeks in three and only the third (the second, fifth, eighth later week) is
rebuilt and scored. A held-out club-week is not rebuilt when the fit weeks
cannot give its TD total or its carries, which would then come from its own
lines. A snapshot with fewer than three later weeks of lines to fit, or with no
unit clean in three of them (the least the TD form needs), is skipped with a
line saying so: the 2026 log began with two weeks after the one in progress and
held every later week from October 3.

Only clean club-weeks are rebuilt: one passer, receivers summing to him in
receptions, yards and TDs, one kicker, and the opposing D/ST's yards allowed
equal to passing plus rushing yards less 6.5 per sack. Where a club-week fails,
the lines written ten minutes or more before its latest write are set aside as
stale, failing that any one or two lines are, and the repair is kept only if
every identity then holds. The `note:` lines count the stale lines and the
fresh ones (written within those ten minutes) set aside separately.

The output is one block per snapshot, then a table pooled over all of them:

- A header with the snapshot, its time, the weeks rebuilt and the lines rebuilt
  by kind. `note:` lines count what was set aside and what was taken as given,
  and the club levels on the one-decimal grid after the gauge pin, the tool's
  reading of the typed-to-computed switch; `fit:` lines give the largest
  residual of each fit (the TD form, completions, yards per carry, the defence
  yardage numbers, the receiver solves), and in 2026 each stays at 1e-6 or
  below.
- Per stat and kind of line: lines scored, the share within 1e-6 relative
  (floor 1e-3 on the denominator; points absolute), the share also accepting
  the feed's three-significant-digit serving of stats 26, 35, 36, 37, 38, 43,
  44, 57, 62 and 63 (and 1e-4 for points), the median and largest error, and
  where the largest occurred.
- `TOTAL`, the computed values with the inputs left out.

## skeleton.py

Takes one or more season files and prints one column per season: the share of
stored lines (or club-weeks) each formula reproduces within 1e-6, a `(p)`
figure beside it where accepting the feed's three-digit serving changes it,
`abs` where the stat is not served that season, and `.` where nothing could be
tested. Then the same by week for every cell between 2% and 98%, and the lines
tested with the largest miss and an example of one.

It reads only weeks every game of which had kicked off when the file was
fetched, since a stored line is then that week's last projection before
kickoff. Projection lines carry no club since 2019, so each is placed on the
club of the player's result that week, or of his nearest week with a result.

The constants that can change before any season are left out, as are points,
which ESPN computes when it serves a line.

Not every row held in all nine stored seasons. One passer line per club-week
holds from 2022, stat 100 at twice stat 99 from 2019, 0.0044 TDs per fumble
from 2020 and one fumble rate per touch from 2023; the band table is absent in
2018, 2019 and 2022; and points allowed reproduce in 2018, 2023, 2025 and 2026
and on 6% of lines or fewer in the other five. Stats first served in 2019 or
2023 show `abs` before.

## What counts as the model still holding

The 2026 log, as the commands at the end of this file run it, and in the last
four rows the same four ways through Friday, December 4, 1:47 PM EST
(`--until 2026-12-04T13:47:27-05:00`), with no `--weeks`:

| Snapshots | Values computed | Within 1e-6 or the feed's rounding |
|---|---|---|
| After each full pass of weeks 5 to 7 and 9 to 12 (23) | 2,511,060 | 99.996% |
| The same, held out | 806,593 | 99.997% |
| Sundays and Wednesdays at 04:00 AM EST from October 4, and the end of the log (19) | 2,103,575 | 99.996% |
| The same, held out | 695,301 | 99.996% |
| After every full pass in the log (31 of 33, weeks 3 to 12; the first two had too few later weeks) | 3,551,596 | 99.996% |
| The same, held out (31 of 33) | 1,156,344 | 99.651% |
| Sundays and Wednesdays at 04:00 AM EST from September 30, and the end of the log (20 of 21; the first had too few later weeks) | 2,136,822 | 99.996% |
| The same, held out (20 of 21) | 703,983 | 98.111% |

The whole-log holdouts fall short only in the snapshots whose constants come
from three later weeks: September 29 and 30 (54.282% of 8,723 values, fit on
weeks 4, 6 and 7) and the end of the log (58.842% of 22,552, fit on weeks 14,
16 and 17). There the TD form has more unknowns than lines (88 against 84 at
the end of the log), so it fits them exactly without fixing its constants, and
the held-out week's TD totals miss, with the plays, carries, extra points and
points allowed built on them. Every other held-out snapshot scores 99.990% or
more, so a held-out score from three fit weeks says nothing about the model.

A later season holds the model when its snapshots look the same. A stat whose
share falls names the formula that changed, and a `fit:` residual that grows
past about 1e-6 names the input whose form changed. Three fits set lines aside
until they are within tolerance (the TD form up to 16, yards per carry and the
yards-per-target week terms up to 12 each), so their residuals stay small by
construction and the `note:` counting what each set aside carries the signal
instead: in 2026 at most 2, 0 and 3 per snapshot.

Four sets of constants in `model.py` can change before any season, and a later
season's stats built on one that changed miss until it is re-read from its
lines:

| Constant | 2026 | Where it shows on a line |
|---|---|---|
| `K_SHARE`, field-goal attempts by distance | 0.238, 0.272, 0.490 | a kicker's stats 75, 78 and 81 over stat 84 |
| `K_DROP`, make-rate offsets | 0.267, 0.156, 0.003 | the extra-point rate (stat 86 / 87) less each distance's make rate (74 / 75, 77 / 78, 80 / 81), where no cap binds |
| `P2_PASS`, `P2_RUSH`, 2-point conversions per try | 0.3243, 0.1922 | the passer's stat 19, and the club's stat 26, over the club's TDs plus its D/ST's stat 105 less its kicker's stat 87 |
| `K_PLAYS`, plays per TD | 0.4905945 | the change in a club's attempts, sacks and carries over the change in its TDs, between two weeks with the same play base |

For the skeleton, run the 2026 file beside the new season's and compare the
columns. In 2026 every row is at 100% with the rounding accepted except the
club-week rows: 14 of 358 club-weeks carry a second passer line (96.1%), and
the target-share and summing rows sit at 93.3% to 97.7% because some club-weeks
hold a stale or unlisted line; stat 62 is at 99.9%. A row falling below the
column beside it, or a stat no longer served, is where a 2026 formula changed;
the dated rows above have changed before.

## The 2026 run, and how it was checked

The analysis that recovered the model ran on an export of the recorder's log
through Thursday, December 3, 6:18 PM EST. On a history holding that log, these
rerun its four regenerations:

```bash
python3 regenerate.py history.sqlite3 season-2026.json.gz --until 2026-12-03T18:18:55-05:00 --weeks 5-7,9-12
python3 regenerate.py history.sqlite3 season-2026.json.gz --until 2026-12-03T18:18:55-05:00 --weeks 5-7,9-12 --holdout
python3 regenerate.py history.sqlite3 season-2026.json.gz --until 2026-12-03T18:18:55-05:00 --moments quiet --weeks 4-12
python3 regenerate.py history.sqlite3 season-2026.json.gz --until 2026-12-03T18:18:55-05:00 --moments quiet --weeks 4-12 --holdout
```

The export was taken at 6:18:54.34 PM, inside a read that finished 0.05 seconds
later, and the history dates a change by when its read finished, so the cut
falls a second later.

These outputs differ from the standalone recorder's database's only where the
history files a line under another club, and in float noise. The history keeps
clubs from October 3, where the standalone database kept one with each line.
Xavier Smith's earlier lines, kept with the Rams, whom he had left by October
3, are filed with no club, which sets aside four Rams club-weeks on September
29 and 30. Austin Ekeler's and Brandin Cooks's, written while ESPN listed them
with no club though its totals for their clubs already counted them, are filed
with those clubs, which rebuilds the three Washington club-weeks the standalone
database set aside on September 29 and 30, and three San Francisco club-weeks
on October 4 (one held out, where the other two are fit weeks). On the
standalone database the quiet-moment runs scored 2,102,289 and 694,872 values,
at the same shares, and the whole-log runs 3,552,712, 1,156,792 (99.632%),
2,136,652 and 704,002 (98.079%). And points scored from each line move a
handful of points values across 1e-6.

Run on the standalone database, with a season file fetched on December 4, 2026,
every scored line of those outputs was identical to the analysis's reference
implementation's saved outputs, its snapshot labels aside (`W5-F1` here for
the analysis's `A_W5-3-SUN`, numbered by full pass within the week), with two
exceptions. A
held-out club-week whose TD total or carries would come from its own lines is
not rebuilt, where the reference scores it on the TD total copied from the week
being scored (7 club-weeks after the full passes and 8 at the quiet moments,
whose 1,458 and 1,837 values all matched), so the held-out counts are lower
and the misses the same. And the notes leave out the reference's `inputs:`
counts, its counts of D/ST rates at their most common value and its `grid:`
share counts. Beyond those, the notes count the lines set aside to repair a
club-week as stale or fresh, where the reference calls all of them
stale (after the full passes, 406 and 22 against its 428, the 22 being Marvin
Harrison Jr.'s lines in two week-5 snapshots, which his passer's totals leave
out), and the pooled largest error of stat 3, an input, reads 2.3e-16 after the
full passes against the reference's 2.2e-16.

Three changes from the reference alter nothing in those runs. Where the
reference divides by zero and gives NaN, the tool gives 0: stat 39 on a line
with no rebuilt carries, as ESPN serves it, and stats 43 and 44 of a club with
no passing TDs. A receiver with no row in the yards solve has no yards base, so
a club-week listing him is not rebuilt, where the reference's minimum-norm
solution gives him 0; every club-week rebuilt without `--holdout` is a fit row,
and no held-out run here reaches it. And a moment with no unit clean in three
fit weeks is skipped, where the reference stops.

On the standalone database, the whole-log runs, which the analysis never made,
match its reference implementation run on the same snapshots in the same way,
except that four Jets receivers' week-5 lines with no rebuilt carries,
which both sides miss, give the reference NaN for stat 39 and so drop out of
its median and largest error, and the TD form's `fit:` residual differs in
three held-out snapshots, below 1e-14 on both sides. The least squares here
agree with numpy's on every system the four parity runs solve, within 15 times
machine precision times the system's condition number. The skeleton
reproduces the analysis's nine-season table, 2018 to 2026, and its counts of
passer lines per club-week, except on the three stored lines with negative
rushing yards (one in 2020, two in 2024). The analysis required the rushing
floor counters to be 0 there and skipped stat 37, but ESPN serves floors of -1
and the polynomial, so here the floor counters' row reads 100.0 in 2020 and
2024 where the analysis's reads 99.9, and stat 37's within-1e-6 row reads 25.9
in 2020 where it reads 25.8.

## same_game.py

Reproduce the correlation and accounting tables in [Same-game projection errors](../../docs/research/same-game-errors.md) with Python 3.12 or later. Run from this directory with a fresh data directory outside the checkout.

```bash
data=$(mktemp -d)
for season in {2018..2026}; do
    python3 fetch.py "$season" "$data/$season.json.gz"
done
python3 same_game.py "$data"/{2018..2021}.json.gz
python3 same_game.py "$data"/{2022..2025}.json.gz
python3 same_game.py "$data/2026.json.gz"
```

Each invocation pools its input seasons. The first block counts offenses and absolute discrepancies, including a sensitivity check restricted to weeks with every projection placed. Each following row gives the side and position pair, number of observations, correlation, standard error from dropping a week at a time, and contributions of magnitude at least 0.015. The two names separated by a slash are the scoring components of the two players in order. The share rows use opportunity counts. The 2026 window ends at week 14 to match the observation. Later ESPN reads can revise past weeks.

## games.py

Reproduce [the within-game error study](../../docs/research/nfl-game-errors.md)
from this directory with the environment from `just install` and curl. Keep the season files
outside the checkout. The two inputs per year are the season file above and
the regular-season rows of nflverse's compressed play by play.

```bash
data=$(mktemp -d)
for year in {2018..2025}; do
    python3 fetch.py "$year" "$data/$year.json.gz"
    curl -fLsS "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_$year.csv.gz" -o "$data/pbp-$year.csv.gz"
done
uv run python games.py "$data"
```

Each four-season block lists the player sample, the games dropped from club
totals, and the correlations for pairs with at least 200 observations. The
range drops whole weeks to estimate sampling error. The indented rows split
a correlation by scoring term and give the spread of the two point errors
added or subtracted, alongside their spread under independence. Club rows give
the mean, standard deviation, 10th, 50th, and 90th percentiles, and correlation
across the game. The final rows compare projected totals, the allocation of
targets (58) and carries (23), and negative receiving touchdowns.

## replay.py

Use the ESPN and nflverse files downloaded above to reproduce [the joint draw experiment](../../docs/research/nfl-game-draw.md). The first command evaluates 2022 through 2025. The next two sample the same game from kickoff and from a fourth down with 17 seconds left. The last times repeated draws after loading the library.

```bash
uv run python replay.py "$data"
uv run python replay.py "$data" --game 2024_15_WAS_NO --runs 2
uv run python replay.py "$data" --game 2024_15_WAS_NO --seconds 17 --runs 2
uv run python replay.py "$data" --game 2024_15_WAS_NO --runs 10000 --benchmark
```

The game command prints one JSON object per run with both teams' remaining lines keyed by ESPN player and stat ids, plus counts of drives still to start. Home comes first at kickoff. With `--seconds`, take the first recorded down at or below that clock with the required fields, possession first. Only regulation and the stats listed in the study are covered. The command uses varying player shares.

For a batch of different inputs, prepare a `Forecast` for each distinct state. From this directory with the same data path, for example, the first two runs start at kickoff and the third starts on the last possession sampled here.

```bash
uv run python - "$data" <<'PY'
import sys
from pathlib import Path
from replay import Forecast, Season, draw_batch, games, prepared, situations, train

data = Path(sys.argv[1])
library, strength = train(data)
season = Season(data / "2024.json.gz")
game = next(g for g in games(data, season, prepared(season)) if g[0] == "2024_15_WAS_NO")
states = situations(*game)
start = Forecast(library, next(states)[0])
live = Forecast(library, next(g for g, _ in states if g.state.seconds <= 17))
for result in draw_batch([(0, start), (1, start), (2, live)], seed=7, concentration=strength):
    print(result.drives, result.lines)
PY
```

To supply projections directly, use `game_draw.Game(key, sides, state)` with two maps from player id to a Counter of projected stats. Use reconciled rosters with the same coverage as `replay.usable`. A single `forecast.draw(run, seed)` and its entry in a batch use the same random streams. Omitting `concentration` fixes the role weights across draws.

## evaluate.py and compare.py

Replay identical inputs through different game models. Use the environment from `just install` on macOS or Linux. Keep the [games.py](#gamespy) downloads and the nflverse player lookup outside the checkout. Run from this directory.

```bash
curl -fLsS https://github.com/nflverse/nflverse-data/releases/download/players/players.csv -o "$data/players.csv"
uv run python evaluate.py "$data" --players "$data/players.csv" --candidate fixed > "$data/fixed.json"
uv run python evaluate.py "$data" --players "$data/players.csv" > "$data/replay.json"
uv run python compare.py "$data/fixed.json" "$data/replay.json" > "$data/change.csv"
uv run python evaluate.py "$data" --players "$data/players.csv" --year 2024 --game 2024_15_WAS_NO --every-play --trace "$data/was-no.csv" > "$data/was-no.json"
```

The JSON report covers one candidate. The CSV compares the second report with the first, with one row per checkpoint, statistic, and loss. Positive gain means lower loss. Match the inputs (including the lookup), sample, seed, and draw count. Preserve the files, model revision, Python version, and command to reproduce a run. Reports include a digest of the input files. The default 32 draws per input and seed 3242 are for iteration. Increase `--runs` and repeat with other `--seed` values before interpreting small differences or tail probabilities. The empirical scores include sampling noise.

### Cases

Fit on 2018 through 2021 and evaluate on 2022 through 2025. Repeat `--year` to restrict the evaluation. These are retrospective tests with [the replay's exclusions and projection repairs](../../docs/research/nfl-game-draw.md#method). Archived projections can change and club placement can use a later appearance. A prospective test needs the inputs as they arrived, including their timestamps and any revisions, and a model frozen before the outcomes. Keeping forecasts is optional. This command does no live collection.

Score kickoff and the first eligible down per game in each of the following groups, in priority order. Use `--every-play` to keep all eligible downs, which weights games with more downs more heavily.

1. The first minute of the second half, five to four minutes remaining, or the last 10 to 20 seconds inside the opponent's 20 (inclusive) trailing by 4 to 8 or 1 to 3.
2. A fourth-quarter gap of 17 or more, trailing by 1 to 8 in the final minute, or third or fourth down with one yard to go.
3. The remaining downs split by quarter.

The target includes the selected play and stops at the end of regulation. A live drive already in progress does not count as a future start. The [player lookup and score fields](../../docs/research/nfl-game-draw.md#replaying-individual-players) put only earlier credits in the input. Total both teams' full boxes and track each side's leading projected QB, RB, two WRs, TE, kicker, and defense by attempts, carries, targets, field goal attempts, or sacks. Missing roles are omitted. A mapped player without a recorded credit has zero for that stat. Unmapped credits stay in the team totals and appear in the panel counts.

### Reading a report

- `distributions` scores remaining stats. CRPS measures error across the whole distribution in the stat's units. RMSE uses the forecast mean. Lower is better for both. Compare actual and forecast means, root mean forecast variance, zero frequency and its Brier score, and inclusive central 50% and 90% interval coverage and width. The intervals drop the same whole number of draws at both ends, rounding down. Ties can raise coverage. Team differences put home first at kickoff and the offense first live.
- `scaled_rmse` uses the pregame projection times the fraction of regulation left. The marginal CRPS reference scales the outcomes for the 64 nearest projections of that statistic from the fitting seasons. Drive counts use all fitting outcomes. These are simple controls. Neither reproduces ESPN's live feed.
- `offense_any` scores the probability of at least one more offensive TD or field goal attempt by the team in possession. The reference spreads the historical event counts uniformly across regulation. The Brier score is the mean squared probability error. Deciles pair forecast probability with observed frequency.
- `correlations` compares pooled Pearson correlations of realized forecast errors with correlations of draws around their own forecast means. Compare teammates and opponents separately on passing, rushing, or receiving yards, kick attempts, sacks, and the downstream scoring check. A constant series gives null.
- `changes` measures revisions of the predicted final total since the previous sampled state, grouped by destination. A positive average revision times remaining error suggests further movement in the same direction. Negative suggests reversal, which draw noise can also cause. The optional trace CSV gives the original projection, recorded total, clock-scaled and simulated final means, and final result at each state. It creates a new file. Side 0 is home.
- `matchups` and `win_probability` check weekly lineup totals, margins, and wins at kickoff. Use up to 100 pairs of disjoint synthetic lineups per week, half favoring a passer with a teammate at WR. Each has one QB, two RBs, two WRs, one TE, one flex, a kicker, and a defense. Each run shares one outcome per game across both lineups. A tie counts as half a win. The correlated reference adds a shared historical game's centered player errors to projected scores, scaling errors by the square root of projected points floored at five. The independent control shuffles each player's draws separately, preserving the exact same marginal samples. These controls only test the downstream effect of dependence.
- The scoring check uses the supported subset of PPR in `scorecard.PPR`. It excludes two-point conversions, return scores, and points allowed. It never feeds points back into a draw. This is a simulation diagnostic, not league scoring or a production season forecast.
- `gain_interval` and the CSV bounds are approximate 95% intervals for relative loss reduction using a paired delete-one-week jackknife. They require at least three weeks and positive reference loss after each deletion. They do not account for tuning on this history or testing many statistics. Read the sample counts alongside rare situations.
- Timings separate setup, evaluation, and time spent in prediction by checkpoint. Prediction includes preparing a state and producing all draws. Peak resident bytes cover the entire process, including the archive and scoring.

### Supplying a candidate

The default `replay` varies player shares. `fixed` holds them constant. To try another model, put a Python module on `PYTHONPATH` and pass its name to `--candidate`. Its `predict(snapshot, runs, seed)` yields exactly one `fantasy_engine.nfl_model.Outcome` per run, in run order. Key independent games by game ID as well as seed and run. Keep the same order across players and both teams.

`fantasy_engine.nfl_model.Snapshot` contains the game key, prepared per-player stat projections, positions, state, possession side, current score, and player stats already recorded. State and possession are absent at kickoff. The state margin and timeouts are relative to the offense. All pairs, including returned lines and future drive counts, are in home, away order. Return **remaining** integer stat counters by ESPN player ID, with a defense on each side. The suite checks counts, passing and receiving identities, opposing defense credits, and kicking brackets before scoring.

## snaps.py

Compare play by play with Joint on the same regulation-only targets. From this directory, after `just install`, run

```bash
uv run python evaluate.py "$data" --players "$data/players.csv" --candidate joint --runs 128 --kickoff-only > "$data/joint.json"
uv run python evaluate.py "$data" --players "$data/players.csv" --candidate snaps --runs 128 --kickoff-only > "$data/snaps.json"
uv run python compare.py "$data/joint.json" "$data/snaps.json" > "$data/snaps-change.csv"
```

Remove `--kickoff-only` from both commands to include live downs. The [season benchmark](../../experiments/README.md) uses the same model with overtime enabled.

A standalone forecast accepts a full `Snapshot` like the one below. The game key identifies the random stream and need not be an archived game. Pass optional home and away club codes in nflverse notation for team pace. With no codes both use league pace.

```python
from fantasy_engine.play_by_play import Forecast

game = Forecast(snapshot, season=2026, week=15, clubs=("KC", "NE"))
draws = list(game.outcomes(range(1024), seed=3242))
```

Each outcome contains remaining credits only, including unlisted players under ID zero. `draw_nfl` adds the recorded stats once. For a live down supply the score, possession, timeouts, field position, down, distance, and seconds left in regulation in the snapshot. `receives_second` identifies the second-half receiver (0 for home or 1 for away). A first-half forecast without it samples the receiver. Use `running=True` and `play_clock` for a clock already running between snaps. `snap_running=True` means the offense has already lined up with a running clock. `up_next` starts from a pending try or kickoff instead of a down, with the side trying or kicking off as the offense, or marks a finished game. At zero seconds a tie goes to overtime and a try is still drawn. For a game already in overtime leave zero seconds of regulation and set the state's `overtime`: its seconds left, and the sides that have had the ball in it, in order. `up_next=Next.UNTIMED` is a down after the period's time ran out on a foul by the defense, at zero seconds or at 1,800 for the first half.

The C++ extension in `native/snaps` simulates decisions, gains, timing, scores, and possession changes. The engine draws two paths per requested slot and resamples complete games using a separate 1,536-game calibration from the pregame inputs. The weight adjustment fades during the second half. Player usage, substitutions, and absences change who gets the credits. The player assignments do not feed back into play calling. Fantasy scoring happens downstream. Bonuses for individual long plays and the full set of league scoring categories are outside this experiment.

The engine includes two frozen NumPy archives of aggregate team outcomes, fitted coefficients, and distributions. The 2022 fit uses 2018 through 2021 and stays fixed for the 2022 through 2025 evaluation. The 2026 fit uses 2018 through 2025 for later forecasts. The team outcomes supply calibration targets. The snap simulator samples no historical play sequences. Player shares use projections and observed usage with no individual pregame history. The archives contain no player IDs or individual projections. They are frozen inputs to this experiment. The original offline fitting pipeline is not part of the checkout.

## returns.py

Run `uv run python returns.py "$data"` with the 2018 through 2025 seasons, play files, and player list used for the game replay. It prints the fitted probabilities of missing zero, one, or five offensive snaps, or the rest of the game. A live snapshot's `injuries` maps a player to offensive snaps since the report, or to `None` for a ruling that he is out.

Name the injured player as the live reader does, from the announcement and the plays credited to each teammate, and take his first injury if his projected workload is at least two. Require another modeled down on offense before the next announcement. Count attempts, sacks, and carries for quarterbacks, and carries and targets for everyone else. Approximate the chance of work on an active snap by projected workload divided by 64, capped at 95%. Fit the mixture by alternating the relative likelihood of each delay for each observation with the mean of those weights. A game ending before another touch contributes the chance of getting none over the snaps left.

The game model uses the work-only fit through 2021 for the 2022 through 2025 backtest and the work-only fit through 2025 from 2026 onward. The tool also prints the fit through 2024 for a check on 2025. For each fit with return announcements, the comparison treats a return before the next opportunity as the latest possible reentry, including when no opportunity follows. This improved the estimated frequency of no further work but raised workload distribution error in the 2026 replay. In a live forecast a return announcement still restores availability immediately.

## tagged.py

Run `uv run python tagged.py "$data" history.sqlite3 --season 2026 --weeks 4 5 6 7 8 9 10 11 12 13` with a copy of any installation's history covering those weeks. It reads each finished game's play list from ESPN without credentials and keeps it in `$data/plays/`.

Take each back, receiver, and tight end projected for at least two carries and targets whom ESPN tagged Questionable or Doubtful during the game, had not tagged before it, and had not announced hurt or back in a play before the tag. Count his offense's snaps from the tag to his next carry or target. Fit one number, the chance he is done for the game, and divide the rest among the delays as `returns.py` does for announced players. Quarterbacks were tagged this way once, so they keep the announced values.

It prints how many got the ball again, how many the stored announced values and a fit to the other weeks expect, and the fitted chances, which the game model stores for 2026 onward. An injury first known from a FantasyCast note uses them too, since no earlier notes are on record to fit.

## exits.py

Run `uv run python exits.py "$data"` with the 2018 through 2025 seasons, play files, and player list, and nflverse's snap counts as [live_odds.py](#live_oddspy) downloads them. It takes about ten seconds and prints, through 2021 and through 2025, the chance that a back, receiver, or tight end is hurt on a play where he gets the ball and on any other snap by his offense, how the chance changes by quarter, and how long an injury lasts.

- **Announced injuries** come from the play-by-play, for the 40 backs, 40 receivers, and 16 tight ends projected highest each week. Their lengths are those `returns.py` fits.
- **Unannounced exits** are in `exits.csv`, one row for each game where a player's snaps fit leaving early. He had less than 65% of his usual share, no touch after those snaps would have run out, and no announcement that he was hurt and out. Each was looked up in news reports, and `cause` says what they gave: `hurt`, `ill`, `benched`, `ejected`, `rested`, `role` for a small planned role, or `unknown`. Only `hurt` counts, and not if he returned to stay. `briefly` marks one who came back and left again. Later exits do not stand out in snap counts, so the early ones are scaled up by the share of the risk that falls early.
- **On or off the ball.** An injury on a touch ends a player's snaps there, and one away from the ball comes some snaps after his last touch. The average gap between the two gives the share of each among the unannounced.

To add a season, `--unchecked` lists the suspected exits that `exits.csv` does not explain yet. Score, touches so far, age, week, and the length of the gain were tried beside the quarter and did not clearly improve predictions on held-out seasons.

## limited.py

Run `uv run python limited.py "$data"` with the 2018 through 2025 seasons, play files, and player list, nflverse's snap counts as [live_odds.py](#live_oddspy) downloads them, and its injury reports:

```bash
for year in {2018..2025}; do
    curl -fLsS "https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_$year.csv.gz" -o "$data/injuries-$year.csv.gz"
done
```

It takes about ten seconds and reproduces [the study of players who play through an injury](../../docs/research/playing-through-injury.md): their points, work, and snaps against healthy players with the same projection, and the fitted chance that one in doubt has a limited role. The record's trial in the game model and its check on 2026 are not part of it.

"Roles the game model draws" prints what the game model stores, through 2021 and through 2025: the chance that a player in doubt keeps each share of his usual snaps, and how that share falls by quarter. To see what it does, run `live_odds.py` with and without `--without limited`, as [below](#live_oddspy): `--kind pregame` at kickoff, and `--kind alone` with `compare --moment halftime` during games. The replay takes who was in doubt from the injury reports, and a season without its file has nobody in doubt.

## usage.py

Run `uv run python usage.py "$data"` with the same files as `returns.py`. The first fit uses 2018 through 2021 for forecasts of 2022 through 2025. The second uses 2018 through 2025 for 2026 onward.

At the first offensive down of a new drive within 16 points, take each back, wide receiver, and tight end projected for at least two carries and targets combined who already had one. Count how much work he would normally have had since his last opportunity, and on later drives alone. Estimate his share of the backs' carries and the team's targets from his projection and usage to that point. The coefficients in order are the intercept, whether he is a back, the two gaps, projected volume in tens, and time remaining in halves.

Fit the chance his role has ended. If he got another opportunity the role continued. Otherwise weight the two explanations for getting none by their relative likelihood, allowing for how often an active player would get nothing on the carries and targets left. Alternate that step with a penalized logistic fit. Future play counts enter only in training. The historical replay uses the down sequence, with injury reports withheld unless supplied separately.

## overtime.py

Run `uv run python overtime.py "$data"` with the play-by-play files for 2018 to 2025. It takes the possessions after an overtime's first with the score level, where the next score wins, and the downs before fourth inside the opponent's 35. With more than 20 seconds left it fits the chance of kicking at once, and the chance of running on a down that does neither kick nor kneel, each by the down and the spot, with a penalty of 1 on both slopes. For the last 20 seconds it prints one rate, adding a kick and a down without one to the count. Penalties and spikes are left out.

The fit through 2021 serves 2022 through 2025, and the one through 2025 serves 2026 onward.

## runbacks.py

Run `uv run python runbacks.py "$data"` with the play-by-play files for 2018 to 2025. It takes under a minute and rewrites `fit-runbacks.json` beside the game model, for both of its fits, and prints the later one.

- **Runbacks.** For kickoffs by where they are caught, punts by how far they are kicked, interceptions by the throw's depth, and lost fumbles by whether they came on a sack: the chance the ball goes nowhere, then the chance of a stop on each yard, one rate for each stretch of yards. A touchdown counts as not stopped by the yards there were to run, so the chance of one follows from where the ball was taken. Past 40 yards, all kickoffs share one set of chances, and so do all punts.
- **Kickoffs** are those kicked at least 30 yards and not recovered by the kicking side: how often they are returned and where they are caught.
- **Punts**, by where they were kicked from: the chance of a touchback and of a return, and where the rest come down.
- **Blocks:** the share of field goals, by distance, extra points, and punts that were blocked, and what followed. A blocked kick is one of the kicker's misses. The chance does not depend on him: from 2018 to 2026, kickers ESPN projected to be more accurate missed less but were blocked as often.
- **Seconds** each kind of play takes, by its yards.

The fit through 2021 serves 2022 through 2025, and the one through 2025 serves 2026 onward. The later one takes kickoffs from the seasons under the current rules alone: 2025 for how often they are returned and from where, and 2024 and 2025 for the rest, since kicks have landed in front of the returners since 2024.

## goal_line.py

Run `uv run python goal_line.py "$data"` with the play-by-play files for 2018 to 2025. It takes under a minute and prints, for each of the game model's two fits, how plays from a team's own 20 or closer differ from what the model gives the same down, distance, and score farther out.

- **Runs, sacks, and completions:** a shift in the log odds of each, which fades with the distance from the goal line.
- **Losses that end in the end zone:** a shift in the log odds of a safety, against how often the model's ordinary run or sack would lose that much.
- **Penalties:** the chance that the offense's penalty gives up a safety.

Each shift is held slightly toward none. Plays inside the last two minutes of a half are left out, and for runs those inside the last five, where a separate fit that already knows the field position takes over. Shifts for scrambles, interceptions, and the depth of throws did not improve predictions on 2022 to 2025 or did not hold across distances, and a shift in all the yards a run gains made too many of them losses, so none of those is used.

The fit through 2021 serves 2022 through 2025, and the one through 2025 serves 2026 onward.

## relief.py

Run `uv run python relief.py "$data"` with the same files as `returns.py`. For each game, take the first modeled down after three consecutive attempts by a quarterback other than the projected starter. Use the replacement's attempts from then on for the passing fit, requiring at least one earlier attempt by the starter. For the rushing share, count the replacement's share of designed carries from that down until a different quarterback passes, runs, or takes a sack. Exclude scrambles and kneels.

Fit completions, interceptions, sacks, and yards per attempt separately by weighted least squares. Give each attempt equal weight and penalize each coefficient except the intercept by 200. The first fit uses the starter's standardized rate. The second adds an indicator for an earlier ESPN projection of at least 15 attempts and that line's standardized rate where available. The simulation uses the first fit unless both the replacement and his earlier line are known. The coefficients through 2021 serve 2022 through 2025 and those through 2025 serve 2026 onward.

The replay reads the earlier weekly projections from available season files back to 2018. A live read can use only earlier weeks the recorder has already kept. Compare at the same three-attempt mark even though the model can recognize the switch earlier. Run `uv run python live_odds.py run "$data" "$data/relief.npz" --kind alone --kind closing --year 2022 --year 2023 --year 2024 --year 2025 --year 2026` and use the report below.

## live_odds.py

Reproduce [the live win chance comparison](../../docs/research/live-win-chances.md). It replays past weeks down by down and scores the play-by-play model, `win_chance.py`, and ESPN's page formula on the same matchups. Use the environment from `just install`, the [games.py](#gamespy) downloads, and `players.csv`, with 2026's two files added the same way for that season. Run from this directory. On a 12-core laptop, storing every question takes about a minute and a half a season with `--processes 10`, and `steady` takes about five.

```bash
uv run python live_odds.py check "$data" --year 2025
uv run python live_odds.py run "$data" "$data/live.npz"
uv run python live_odds.py report "$data/live.npz"
uv run python live_odds.py report "$data/live.npz" --year 2025
uv run python live_odds.py run "$data" "$data/scores.npz" --kind scores --year 2022 --year 2023 --year 2024 --year 2025 --year 2026
uv run python live_odds.py report "$data/scores.npz"
for step in goals gaps calibration shares injuries limited; do
    uv run python live_odds.py run "$data" "$data/no-$step.npz" --kind pregame --without "$step"
    uv run python live_odds.py compare "$data/live.npz" "$data/no-$step.npz"
done
uv run python live_odds.py run "$data" "$data/no-usage.npz" --kind alone --kind closing --without usage
uv run python live_odds.py compare "$data/live.npz" "$data/no-usage.npz" --moment Q4
uv run python live_odds.py run "$data" "$data/firmer.npz" --kind pregame --kind together --firmer 10
uv run python live_odds.py compare "$data/firmer.npz" "$data/live.npz"
uv run python live_odds.py run "$data" "$data/top.npz" --year 2026 --fit 2022 --kind pregame
uv run python live_odds.py report "$data/top.npz"
uv run python live_odds.py clubs "$data" --year 2025
uv run python live_odds.py steady "$data" --repeats 12
```

- `run` stores one row per question. Without `--year` it covers 2022 through 2025. It draws from the shipped fit for the season: 2018 to 2021 before 2026, 2018 to 2025 from then on. `--fit 2026` picks one for every season, and `--fits DIR` takes `fit-YYYY.npz` files from a directory, one per season. The record's main tables used fits for 2023, 2024, and 2025 that are not in the repository.
- The record was made at commit `4931fcd5`, while the model still corrected ESPN's club totals by its past misses. Its rows for that correction ran there, with `--without totals`.
- `--kind` limits the questions: `alone` for each player and club by situation, `pregame` for those at kickoff only, `together` for every game at one point, `sunday` for the clock on the wall, `closing` for one game left, and `scores` for the winner, the home margin, and the total of each NFL game.
- `report` scores the rows. The intervals treat each week as one observation.
- `scores` sets each final score, overtime included, against three simple forecasts at kickoff: the closing line, the score ESPN projects through the points each defense allows, and no forecast at all. Each is given the spread of its own misses from 2018 through 2021, so "the average" is home advantage alone and the usual total. During a game it sets the winner against nflverse's win chance from the same down, without the betting line and with it. Late in a game scores bunch on a few values, so more than 80% of results land in the middle 80%.
- `compare` sets two runs of the same questions side by side. "Borne out" is the slope of the miss on the move: 1 when results made all of it, 0 when they made none.
- `clubs` follows club totals from ESPN's projection to the draws.
- `lean.py "$data"` prints ESPN's average miss by season and by the kind of game, for 2018 through 2026. Add nflverse's snap counts to the same directory for the games cut short:

```bash
for year in {2018..2026}; do
    curl -fLsS "https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_$year.csv.gz" -o "$data/snaps-$year.csv.gz"
done
uv run python lean.py "$data"
```

- `live_cases.py` holds the replay: the plays' credits, the situations, and the forecast from any down.

## joint.py

The joint game model forecasts both teams' remaining regulation stats. `fantasy_engine.nfl_model` draws from it on any installation, and `joint.py` fits it here, on the same files and evaluation split as [the comparison suite](#evaluatepy-and-comparepy). It has no live data reads and does not change installed season odds.

### Build the fitted data

```bash
uv run python joint.py "$data" --players "$data/players.csv"
```

This fits 2018 through 2021 and rewrites `nfl_model.json.xz` in the engine package, the file every release ships: the fitted parameters, and each game's plays, clock, field position, and downs. It holds no player ids and no individual projections. The same inputs give the same bytes on the same machine. Raise `FORMAT` in `nfl_model.py` whenever the file's layout or the meaning of its values changes, so that code never draws from a file built for another version. ESPN revises its archived projections, so keep the inputs of a build that has to be repeated.

### Draw a game

From this directory, load the shipped fit once and prepare each distinct input once. `Model(joint.fit(data, ids))` draws from a fresh fit instead. The example takes the archived pregame projection and a recorded fourth down. Replace those snapshots with any matchup using the same fields.

```bash
uv run python - "$data" <<'PY'
import sys
from collections import Counter
from pathlib import Path
from game_cases import archive, cases, player_ids
from game_draw import draw_batch
from fantasy_engine.nfl_model import load

data = Path(sys.argv[1])
ids = player_ids(data / "players.csv")
model = load()
game = next(archive(data, [2024], ids, Counter(), "2024_15_WAS_NO"))
states = cases(*game, every=True)
pregame = next(states)[2]
live = next(s for _, _, s, _ in states if s.state.seconds == 17)
start = model.prepare(pregame)
late = model.prepare(live)
for outcome in draw_batch([(0, start), (1, start), (2, late)], seed=3242):
    print(outcome.drives, outcome.lines)
PY
```

- For a standalone distribution, use `model.predict(snapshot, runs=10000, seed=3242)`. Each result is one shared box. For a season simulation use `forecast.draw(run, seed)` or `draw_batch` with one prepared forecast per request. The same game key, input, seed, and run give the same draw regardless of batch order. Use distinct game keys. The batch interface is scalar.
- Construct a `Snapshot` with the game key, two maps of ESPN player IDs to projected stat counters, a player-to-position map, `state`, `offense`, the current score, and two maps of stats already recorded. Pairs always put home first. At kickoff use `None` for both state and offense, `(0, 0)` for score, and `({}, {})` for recorded lines. Use complete rosters including each defense, with the [same stat coverage as the replay](../../docs/research/nfl-game-draw.md#method). The archive loader handles club placement. Negative receiving TDs are repaired on a copy when allocating catches.
- Before a live down set offense to 0 for home or 1 for away. Pass a `State` with regulation seconds, the offense's lead (negative if trailing), yards to goal, down, yards to go, and offense and defense timeouts. Keep the lead consistent with the supplied score. The model uses the lead. If known, pass `recent_passers` as two tuples of the last three pass-attempt player IDs per team, oldest first. Pass `unavailable` player IDs to `prepare` to remove them from future allocations. This leaves the projected team workload intact.
- Add the returned counters to the recorded stats once for final lines. Work out the categories in `nfl_scoring.DERIVED`, such as a 300-yard game, from the sum instead of adding them. Missing counters mean zero. ID 0 collects unassigned credits, including replacement work without a named backup. A live drive has already started. Zero seconds ends regulation. Untimed plays, pending tries as standalone inputs, overtime, and stats outside the replay are unsupported.

### Compare with the replay

```bash
for candidate in replay joint; do
    uv run python evaluate.py "$data" --players "$data/players.csv" --candidate "$candidate" > "$data/$candidate-all.json"
    uv run python evaluate.py "$data" --players "$data/players.csv" --candidate "$candidate" --kickoff-only --runs 128 > "$data/$candidate-pre.json"
done
uv run python compare.py "$data/replay-all.json" "$data/joint-all.json" > "$data/all.csv"
uv run python compare.py "$data/replay-pre.json" "$data/joint-pre.json" > "$data/pre.csv"
```

### What a draw uses

1. Fit each team stat's response to its projection on the training seasons, bounding slopes between zero and one. Model both teams together. Weight historical boxes by an approximate ratio of two multivariate normal densities, one conditional on the projections and one unconditional. The quadratic term accounts for the spread already explained by projections. Add 0.12 to the standardized covariance diagonals to stabilize correlated stats like attempts and completions. Only the weights use this approximation. The sampled events themselves carry the integer counts, shared yardage, turnovers, and opposing defensive credits.
2. Live, take the nearest eligible down per historical game within a clock window in the same half. Match possession, margin, time, down, distance, field position, and timeouts. Apply the projection weights to the remaining stats, centering the quadratic term by the fraction left. Soften concentrated weights toward an effective sample size of 24 games, or half the available games for a smaller pool. Draw one continuation. No fantasy score enters the selection.
3. Translate the opening drive by the difference in starting field position. Bound gains by the field, give both ends of a touchdown pass the remaining yards, and resample an opening-drive field goal using its translated distance and a logistic fit to makes and misses. Exclude out-of-range attempts and constrain subsequent snaps near expiry. The historical sequence still supplies later possessions. A different kick result does not cause the later strategy to be replayed from scratch.
4. Share opportunities using projected role weights and one random workload multiplier per player and role. Recorded targets and carries update the corresponding gamma distributions continuously. Allocate ordinary catches and carries by the observed gain mix for that role, separating deeper receivers and mobile passers by projected efficiency. The [allocation evidence](../../docs/research/nfl-game-draw.md#workloads-in-the-joint-model) informs the workload and substitution settings. These are approximate usage rules. Explicit availability takes precedence.
