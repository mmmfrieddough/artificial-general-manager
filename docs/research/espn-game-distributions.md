# Drawing both teams' NFL box scores around ESPN projections

**Research date:** December 18, 2026. Regular seasons 2019 through 2025.
**Status:** Dated evidence for #832. No feature or change to ESPN's forecasts
is authorized here.

**Derived.** Sharing a game improved the predicted spread of NFL play
counts. It did not clearly improve fantasy matchup predictions. An
experimental draw kept passing and receiving totals together and reproduced
the direction of the quarterback correlations. It gave starting defenses
0.73 points too much on average relative to ESPN. The [matchup
comparison](#fantasy-matchups) tests that draw against the engine's
correlated player scores.

## What the archive supplies

**Observed.** One request per season, substituting the year in this example.

```http
GET /apis/v3/games/ffl/seasons/2025/segments/0/leaguedefaults/3?view=kona_player_info
Host: lm-api-reads.fantasy.espn.com
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}
```

Josh Allen's week 1 projection, response excerpt beginning at the weekly row:

```text
{"appliedTotal":20.83450195,"externalId":"20251","id":"1120251","proTeamId":0,"scoringPeriodId":1,"seasonId":2025,"statSourceId":1,"statSplitTypeId":1,"stats":{"0":32.60893388,"1":20.58905179,"2":12.01988209,"3":237.8772664
```

**Derived.** Take weekly rows (split 1), through week 17 before 2021 and
18 thereafter, except 2023 week 1 (see [weekly accuracy](espn-projection-accuracy.md)
§1). Match projections (source 1) to results (source 0) by player, season,
and week. Start with the result's club and event ID. For the one duplicate
2020 result with a nonzero score, keep the scoring row.

**Observed.** The [nflverse weekly rosters](https://github.com/nflverse/nflverse-data/releases/tag/weekly_rosters)
(`roster_weekly_YEAR.csv`, regular season) supply an independent team by
season, week, and ESPN player ID. For example, the start of a 2022 row
whose week field is 9:

```text
2022,HOU,WR,WR,14,DEV,Davion Davis,Davion,Davis,1996-10-23,71,195,Sam Houston State,00-0035101,3933568
```

**Derived.** A join requiring a result lost 41 of 42,100 projections with
positive attempts, carries, or targets. Restore those and three more kicking
lines using the weekly roster, leaving absent result stats at zero. The 44
include lines for the cancelled Buffalo at Cincinnati game. Resolve the two
zero-score Luke Willson duplicates in favor of Baltimore, where the roster
puts him in weeks 11 and 12 of 2020. Map clubs by the 2025 pro team IDs,
with OAK and LV together, LAR as LA, and WSH as WAS.

Of 1,856 events, 1,851 had two clubs each with actual and projected pass
attempts and projected carries and targets. The cancellation had no actual
attempts. Tennessee (2022 week 9), Seattle (2023 week 15), Cincinnati (2025
week 2), and Washington (2025 week 4) lacked projected attempts. Require
each club's projected completions, passing yards, and passing TDs (1, 3, 4)
to equal catches, receiving yards, and receiving TDs (53, 42, 43) within
0.001 each.

- Houston's week 9 of 2022 lacked exactly Davis's line, including 9.243725526
  yards. Adding him reconciled all three counts.
- Kyle Sloter's 2019 week 13 projection, 1.246631025 passing yards, made
  Arizona fail by that amount. Of the other failing teams that week, only
  Detroit balanced on adding it. Assign it to Detroit for this analysis.
  This uses the identities being tested, so it is an inference about the
  forecast, not independent confirmation of his roster.

Together these changes reconciled 28 of the original 242 failing teams and
exposed two more (Houston in 2025 week 8 and New England in week 9).
Excluding games where either team still fails leaves 924 games to fit
(2019 to 2022) and 725 to test (2023 to 2025). This can underrepresent
games with late changes.

### Where the remaining 216 team totals disagree

**Derived.** Test the following explanations in order. None of these cases
enters the balanced sample.

| Teams | Evidence |
|---:|---|
| 17 | Setting aside one or two receivers with targets balances all three totals. This cannot establish which projection was current. |
| 1 | Baltimore had two full quarterback lines, detailed below. |
| 182 | The listed receivers appear to account for only 69% to 99.5% of targets. |
| 14 | Receiving exceeds passing by 1.03 to 1.37 yards with just one projected passer. |
| 2 | Washington in 2021 week 15 and Buffalo in 2024 week 6 fail for other reasons. |

**Derived.** Check for missing shares independently of yardage using the
[observed share increments](espn-projection-model.md). Try totals from
0.5% to 150% in half-point steps. Keep a total if dividing the listed
targets by that fraction implies 0.90 to 1.00 targets per pass attempt,
and each receiver's fraction of the listed targets times that total is
within 0.000005 percentage points of a half-point step. The bounds cover
the 0.908 to 0.989 range on balanced teams. On 3,482 of 3,486 balanced
teams the only answer was 100%. On the 182 above, the missing fraction
correlates .984 with the fraction of passing yards missing. In Houston's
2024 week 10 the shares total 74%, Nico Collins has a zero line, and the
receivers have 173.97 of 254.44 passing yards. This pattern identifies
a shortfall without identifying who owned it.

**Inferred.** The 14 small excesses fit an absent backup passer. All are
from 2019 to 2021, when only six of 1,443 balanced teams had a single
projected passer. In all 14, the opposing defense also projects more sacks
and interceptions than appear on the passing team. No backup stats were
imputed.

**Derived.** Washington's shares total 100% but its passers have 8.76
extra yards. In Buffalo, six receivers fit the same target total (95.35%
of attempts), while Ty Johnson and Ray Davis fit a different scale.
The stored rows give no common update time to resolve these two cases.

- Baltimore, week 8 of 2025, event 401772759, had 210.1084525 yards for
  Cooper Rush and 190.1213414 for Tyler Huntley against 211.887406742
  receiving. Adding both overstates that total by 188.342387158. Neither
  alone balances it. The [ESPN box score](https://www.espn.com/nfl/boxscore/_/gameId/401772759)
  credits only Huntley with passes. That cannot establish when each forecast
  was current.
- Even without a join, summing all projections across the NFL left unequal
  passing and receiving yards in 89 of 123 weeks. In 2020 week 4 passing
  exceeded receiving by 111.751771184 yards. Adding `&scoringPeriodId=4`
  and replacing the filter with
  `{"players":{"limit":5000,"sortPercOwned":{"sortAsc":false,"sortPriority":1}}}`
  returned the same 1,093 player IDs and the same gap. Club assignment
  alone cannot explain it. The archive cannot distinguish missing lines
  from different update times or prove what was visible at kickoff.
- Even among retained games, 13 receiving TD projections were negative,
  including Tommy Tremble (4372780), 2023 week 2, stat 43 of -0.006315176.
  No nonnegative count can have that mean. See also the [projection
  reconstruction](espn-projection-model.md) on historical receiver lines.

## How much each count varies

**Derived.** For projected count m above zero and result y, compare Poisson(m)
with a normal of mean m and variance f times m, rounded to the nearest
integer and floored at zero. Fit f as sum of squared errors divided by sum
of projections. Rounding and flooring can move the mean, especially for
rare events. This is a diagnostic comparison. Score the whole distribution
by the mean sum over integers k from 0 to 159 of (Pr[count ≤ k] minus
the indicator y ≤ k) squared. Lower is better within a row. Each row has
1,450 test team games except kicks with 1,447 each.

| Stat (ESPN id) | Mean projected | Mean actual | Fit f | Poisson | Rounded normal |
|---|---:|---:|---:|---:|---:|
| Pass attempts (0) | 33.45 | 32.87 | 1.84 | 4.291 | 4.234 |
| Carries (23) | 27.24 | 26.88 | 2.09 | 4.154 | 4.062 |
| Attempts plus carries | 60.69 | 59.75 | 1.18 | 4.731 | 4.728 |
| Targets (58) | 32.06 | 31.34 | 1.80 | 4.095 | 4.054 |
| Passing TDs (4) | 1.40 | 1.47 | 0.84 | 0.614 | 0.611 |
| Rushing TDs (25) | 0.92 | 0.91 | 0.98 | 0.483 | 0.488 |
| Passing plus rushing TDs | 2.32 | 2.39 | 0.72 | 0.737 | 0.730 |
| Interceptions thrown (20) | 0.76 | 0.74 | 1.12 | 0.441 | 0.450 |
| Fumbles lost (72) | 0.52 | 0.49 | 1.00 | 0.334 | 0.348 |
| Field goals made (83) | 1.65 | 1.69 | 0.91 | 0.678 | 0.679 |
| Extra points made (86) | 2.11 | 2.18 | 0.87 | 0.766 | 0.766 |

**Derived.** For yardage, continuous normal draws around ESPN with constant
variance (training mean squared error) or variance proportional to projected
yards (same f formula) scored almost alike. Mean continuous ranked probability
score (CRPS) was 39.23 versus 39.20 for passing and 26.78 versus 26.72 for
rushing (24). Small differences here and in the count table do not establish
a winning family.

## What changes when the two teams share a game

**Derived.** Pearson correlations of actual minus projected totals. Enter
each club once against its opponent for cross-team pairs. Volume counts
attempts plus carries, excluding sacks. TDs count passing plus rushing.

| Pair | Fit | Test | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|
| Own attempts and carries | -.393 | -.355 | -.328 | -.383 | -.361 |
| Own attempts and passing yards | .629 | .611 | .578 | .604 | .652 |
| Own carries and rushing yards | .744 | .730 | .746 | .721 | .726 |
| Own TDs and field goals made | -.244 | -.277 | -.223 | -.310 | -.303 |
| Volume and opponent volume | -.474 | -.512 | -.529 | -.506 | -.514 |
| TDs and opponent TDs | .212 | .147 | .151 | .135 | .149 |
| TDs and opponent attempts | .291 | .247 | .261 | .262 | .214 |
| TDs and opponent carries | -.259 | -.218 | -.233 | -.193 | -.223 |

**Derived.** Compare two normal forecasts for the game sum and difference
around ESPN's sum and difference. Under independence use twice the pooled
team mean squared error as variance. For the paired version use the mean
squared error of the sum or difference itself. Both use training errors only.
The table gives predicted standard deviations, actual test root mean squared
error, and test CRPS per game.

| Quantity | Independent | Paired | Observed | Independent CRPS | Paired CRPS |
|---|---:|---:|---:|---:|---:|
| Volume sum | 12.03 | 8.72 | 8.46 | 4.928 | 4.741 |
| Volume difference | 12.03 | 14.61 | 14.50 | 8.329 | 8.243 |
| TD sum | 1.87 | 2.06 | 2.03 | 1.1401 | 1.1393 |
| TD difference | 1.87 | 1.66 | 1.74 | 0.9749 | 0.9721 |

The test volume correlation was -.505 before screening projected totals.
Actual passing and receiving yards also differed on 66 retained team lines.
Excluding those games as well left 697 test games, correlation -.506, and
volume sum scores 4.938 versus 4.759. This last check uses results to
select games and serves only as a sensitivity check.

## Sharing opportunities and checking fantasy scores

**Derived.** For the player with the most projected targets, then separately
the most projected carries, take his projected fraction p of the club total.
Given the actual total n, compare a binomial share with a beta-binomial
share of the same mean. Fit the latter's intraclass correlation as the sum
of (player count minus np) squared less np(1-p), divided by the sum of
n(n-1)p(1-p), omitting p = 1. Score as above through k = 99. On 1,450
test rows, the gain was larger for carries (correlation .0692, score 2.263
to 2.213) than targets (.0105, 1.508 to 1.504). This isolates allocation
given volume.

**Derived.** Recheck [weekly accuracy](espn-projection-accuracy.md) §8 with
the template's PPR totals. Rank within the initial 1,851 games by week
and position among players with a projection beyond stat 210 and an actual
stat beyond 155 to 157. Take the top 12 QBs, TEs, and defenses and 30 WRs,
then keep pairs in the balanced games. Correlate errors divided by the
square root of projected points floored at five. A constant position factor
cancels. The signs recur across all three test seasons.

| QB paired with | Earlier | Fit | Test | Test pairs |
|---|---:|---:|---:|---:|
| Own WR | .38 | .391 | .337 | 707 |
| Own TE | .27 | .263 | .272 | 321 |
| Opposing D/ST | -.63 | -.533 | -.610 | 72 |
| Opposing QB | .28 | .325 | .172 | 248 directed |

Multiple pairs share games. The small defense sample ranges from -.436 to
-.730 by test season.

## Drawing the game

**Observed.** [nflverse schedules](https://github.com/nflverse/nflverse-data/releases/tag/schedules)
(`games.csv`) link ESPN event IDs to [play by play](https://github.com/nflverse/nflverse-data/releases/tag/pbp)
(`play_by_play_YEAR.csv.gz`). For example, the 2025 schedule row through
the ESPN ID:

```text
2025_08_CHI_BAL,2025,REG,8,2025-10-26,Sunday,13:00,CHI,16,BAL,30,Home,14,46,0,2025102601,59953,,202510260rav,28528,401772759
```

**Derived.** Count distinct `fixed_drive` values per game and `posteam`
with a pass, run, kneel, spike, punt, or field goal. Require projected
field goals made on each team, losing three games in each period. Fit on
921 games. For the experiment, take the 663 of 722 later games with one
projected passer per side. This leaves 234, 221, and 208 games respectively
and no 2025 week 1. Every completed pass then has an unambiguous passer.

For each test game, use every training game twice, swapping sides. Keep
the two teams' drive counts and errors together throughout each of the
1,842 draws. This samples a box score directly. No plays are run in order.

1. Add the training game's actual minus projected counts to the test
   projections for passing TDs, other catches, missed targets, untargeted
   attempts, rushing TDs, other carries, interceptions, fumbles lost,
   sacks, and field goals made and missed. Shift each series to its
   projected mean, clipping at zero and spreading any excess equally over
   positive draws until the mean holds. Round up with probability equal to
   the fractional part. Cap interceptions at incompletions (1,149 team
   draws). Raise drives to cover offensive TDs, turnovers, and field goal
   attempts where necessary (2,299 of 2,442,492 team draws).
2. Allocate each count by the players' projected shares of that category,
   drawing multinomial counts. Use positive TD weights only. For non-TD
   catches and missed targets, multiply each player's weights by the same
   random factor. Draw it from a gamma with shape p(1/rho - 1), divided
   by that shape, where p is his target share and rho the fitted target
   correlation above. Do the same separately for non-TD carries with carry
   shares and their fitted correlation. Players without a share get none.
3. Start each player's yards at simulated catches times projected yards
   per catch. Add normal errors with standard deviation 9.73 times the
   square root of catches. Adjust in proportion to catches so the errors
   sum to the training team's yard error at its actual catch count
   (actual yards less actual catches times projected yards per catch,
   centered across training teams). Round as above and credit the passer
   with the sum. Repeat for carries with 6.33. Fit each scale on players
   with projected opportunities by removing the team's error proportional
   to actual counts, summing squared residuals, dividing by the sum over
   teams of total count less sum of squared counts over total count, then
   taking the square root.
4. Split lost fumbles by projected losses among players with opportunities,
   moving overflow to a player with capacity. Split made kicks by projected
   makes in the three distance groups. Draw interception and fumble returns
   for TD as binomial subsets of those turnovers using projected rates.
   Use Poisson counts at projected rates for other return TDs, blocks, and
   safeties. Split post-TD opportunities among made extra points, passing
   and rushing conversions, and other outcomes by projected counts.
5. Score the defense from opponent turnovers, sacks, points and yards, and
   its own returns, blocks, and safeties. Deduct 6.5 yards per sack with
   stochastic rounding. Count offensive and kick return TDs, field goals,
   and successful conversions toward points allowed. Use the 2025 PPR
   template's scoring bands. Rescoring the archived lines with that
   template's `mSettings` rules reproduced both `appliedTotal` values within
   0.00001 for all 17,381 positive projections in the six fantasy positions.

**Derived.** One simulated Philadelphia versus Minnesota game (2023 week
2, event 401547410, first draw with NumPy seed 832):

| Team | Drives | Completions / attempts | Passing yards / TD | Carries / yards / TD | Sacks taken | INT thrown | Fumbles lost | FG / XP made |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Philadelphia | 11 | 20 / 36 | 238 / 1 | 24 / 98 / 1 | 2 | 1 | 0 | 1 / 2 |
| Minnesota | 10 | 27 / 40 | 416 / 2 | 22 / 76 / 0 | 2 | 1 | 0 | 4 / 2 |

Philadelphia's receiving lines were 4 for 38, 1 for 4, 4 for 44, 6 for
79 and the TD, and 5 for 73. They sum to the passer's 20 for 238 and one
TD. Across players with nonzero projections, the mean absolute differences
between simulated means and ESPN were 0.034 targets, 0.050 carries, 0.38
receiving yards, and 0.30 rushing yards. These include sampling error.

| Opponents' correlation | Observed | Simulated |
|---|---:|---:|
| Drives | .852 | .831 |
| Attempts minus projection | -.152 | -.260 |
| Carries minus projection | -.563 | -.599 |
| Plays (attempts, carries, and sacks) minus projection | -.531 | -.488 |
| Offensive TDs minus projection | .160 | .185 |

Drive counts move together while plays move apart. Drawing drives jointly
can reproduce the former without getting the pass and run split right.

## Fantasy matchups

**Derived.** In each of 52 test weeks rank positive projections in the
simulated games, taking 12 each at QB, TE, K, and D/ST and 30 each at RB
and WR. This includes projected players who scored zero. The comparison
above with earlier research instead ranks before screening and requires
an appearance. On the simulation pool the observed and simulated
correlations of standardized QB errors were .352 and .376 with his WR,
.272 and .311 with his TE, -.562 and -.646 with the opposing defense, and
.228 and .170 with the opposing QB. Center simulated errors on each
player's simulated mean for these correlations.

Sample 200 disjoint lineup pairs per week with replacement between pairs
(Python random seed 832). Each side has one QB, two RBs, two WRs, one TE,
one kicker, one defense, and one additional RB or WR. Shuffle the draw
order independently per NFL game, keeping players within a game together.
Compare the empirical forecast with the engine's normal distribution using
its position spreads and same-game correlations. Give a tie half a win.
Lower is better for both CRPS and squared error of win probability (Brier).
The final column shifts each set of simulated margins back to ESPN's
projected mean to isolate the shape of the distribution.

| Measure | Engine | Game draw | Mean restored |
|---|---:|---:|---:|
| 2023 margin CRPS | 18.241 | 18.243 | 18.255 |
| 2024 margin CRPS | 17.374 | 17.362 | 17.378 |
| 2025 margin CRPS | 18.105 | 18.148 | 18.124 |
| All weeks margin CRPS | 17.897 | 17.907 | 17.908 |
| All weeks Brier | .23528 | .23536 | .23548 |

Lineup total CRPS was 12.517 versus 12.523. The 10,400 matchups reuse
players and outcomes. Across 52 paired weekly averages the draw's margin
CRPS was worse by 0.010 with standard error 0.010. Two more runs changing
the draw and shuffle seed to 834 and 835 left gaps of 0.008 and 0.010.
The engine uses a continuous distribution and the simulation a finite
sample. These small gaps show no clear advantage for the draw.

**Derived.** The shipped engine's [position spreads](espn-projection-accuracy.md)
use 2021 to 2025, overlapping the test period. Refit on the 921 training
games only, using the same weekly pool sizes as the simulation comparison.
For each position divide summed squared errors by summed projections
floored individually at five. Keep the engine's 2018 to 2021 correlations.
The refitted baseline scored 17.897 on margin CRPS and .23528 on Brier,
unchanged at the precision shown. This is a retrospective comparison.
The later seasons were inspected during development of the experiment.

**Derived.** The square root of the draw's mean predicted margin variance was
30.59 points against 31.80 for the engine and a root mean squared error
around ESPN of 31.78. At RB those figures were 7.32, 7.76, and 7.73.
Starting defenses averaged 0.73 points above their projections. Across
all 1,326 team games the yards-allowed band alone contributed 0.41 points
above ESPN's band expectation. Getting average yards right cannot ensure
the right probability of crossing each scoring threshold.

**Untested.** This experiment does not establish the value of simulating
individual drives, handling multiple passers, or predicting real manager
lineups. It omits rare scoring plays such as offensive fumble recovery TDs,
allows unbounded yard errors, and does not enforce a legal sequence of
possessions. It fails the requirements of preserving every ESPN mean and
demonstrably beating the simpler forecast.
