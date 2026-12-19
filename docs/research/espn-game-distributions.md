# Drawing both teams' NFL box scores around ESPN projections

**Research date:** December 18, 2026. Regular seasons 2019 through 2025.
**Status:** Dated evidence for #832. No feature or change to ESPN's forecasts
is authorized here.

**Derived.** Pass attempts and carries each varied much more than a Poisson
draw implies. Their sum varied less than drawing them independently would
suggest. Opponents also split a limited number of opportunities. Treating
their totals as independent gave too much variation in the combined count
and too little in the difference. This held in each test season.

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
and week. Use the result's club and event ID. For three duplicate 2020
result pairs keep the nonzero score or the first if both zero. Sum each stat
over result rows, with missing values zero. This reconstructs the pool in
hindsight. A projected player without a result has no assignment here. That
affected 41 of 42,100 rows with positive attempts, carries, or targets.

Of 1,856 event IDs, 1,851 had two clubs each with actual and projected
pass attempts and projected carries and targets. Require each club's
projected completions, passing yards, and passing TDs (1, 3, 4) to equal
catches, receiving yards, and receiving TDs (53, 42, 43) within 0.001 each.
That leaves 905 games to fit (2019 to 2022) and 724 to test (2023 to 2025).
Both teams always stay together. The selection can underrepresent games
with late changes.

### Why summing every row can fail

**Derived.** In 242 of the initial 3,702 team games the projected yards
failed that check. In order, assigning unmatched projections to the closest
result week that season (earlier on a tie) balanced all three totals in 25,
removing one or two targeted receivers after that balanced 17 more, and
one had two passers each projected over ten attempts. The other 199 remain
unexplained. None of these repairs enters the fit or test.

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
1,448 test team games except kicks with 1,445 each.

| Stat (ESPN id) | Mean projected | Mean actual | Fit f | Poisson | Rounded normal |
|---|---:|---:|---:|---:|---:|
| Pass attempts (0) | 33.45 | 32.87 | 1.84 | 4.284 | 4.229 |
| Carries (23) | 27.24 | 26.85 | 2.10 | 4.169 | 4.074 |
| Attempts plus carries | 60.68 | 59.72 | 1.19 | 4.739 | 4.736 |
| Targets (58) | 32.06 | 31.34 | 1.80 | 4.092 | 4.051 |
| Passing TDs (4) | 1.40 | 1.47 | 0.84 | 0.614 | 0.611 |
| Rushing TDs (25) | 0.92 | 0.91 | 0.98 | 0.482 | 0.488 |
| Passing plus rushing TDs | 2.32 | 2.38 | 0.72 | 0.736 | 0.728 |
| Interceptions thrown (20) | 0.76 | 0.74 | 1.13 | 0.442 | 0.450 |
| Fumbles lost (72) | 0.52 | 0.49 | 1.01 | 0.334 | 0.348 |
| Field goals made (83) | 1.65 | 1.69 | 0.91 | 0.679 | 0.680 |
| Extra points made (86) | 2.11 | 2.17 | 0.87 | 0.764 | 0.763 |

**Derived.** For yardage, continuous normal draws around ESPN with constant
variance (training mean squared error) or variance proportional to projected
yards (same f formula) scored almost alike. Mean continuous ranked probability
score (CRPS) was 39.26 versus 39.23 for passing and 26.79 versus 26.74 for
rushing (24). Small differences here and in the count table do not establish
a winning family.

## What changes when the two teams share a game

**Derived.** Pearson correlations of actual minus projected totals. Enter
each club once against its opponent for cross-team pairs. Volume counts
attempts plus carries, excluding sacks. TDs count passing plus rushing.

| Pair | Fit | Test | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|
| Own attempts and carries | -.392 | -.354 | -.328 | -.383 | -.359 |
| Own attempts and passing yards | .629 | .611 | .578 | .604 | .653 |
| Own carries and rushing yards | .746 | .730 | .746 | .721 | .726 |
| Own TDs and field goals made | -.240 | -.279 | -.223 | -.310 | -.310 |
| Volume and opponent volume | -.474 | -.518 | -.529 | -.506 | -.537 |
| TDs and opponent TDs | .206 | .144 | .151 | .135 | .139 |
| TDs and opponent attempts | .295 | .244 | .261 | .262 | .203 |
| TDs and opponent carries | -.265 | -.219 | -.233 | -.193 | -.227 |

**Derived.** Compare two normal forecasts for the game sum and difference
around ESPN's sum and difference. Under independence use twice the pooled
team mean squared error as variance. For the paired version use the mean
squared error of the sum or difference itself. Both use training errors only.
The table gives predicted standard deviations, actual test root mean squared
error, and test CRPS per game.

| Quantity | Independent | Paired | Observed | Independent CRPS | Paired CRPS |
|---|---:|---:|---:|---:|---:|
| Volume sum | 12.05 | 8.74 | 8.42 | 4.916 | 4.725 |
| Volume difference | 12.05 | 14.63 | 14.56 | 8.357 | 8.271 |
| TD sum | 1.88 | 2.06 | 2.02 | 1.1365 | 1.1358 |
| TD difference | 1.88 | 1.67 | 1.74 | 0.9745 | 0.9716 |

The test volume correlation was -.505 before screening projected totals.
Actual passing and receiving yards also differed on 65 retained team lines.
Excluding those games as well left 696 test games, correlation -.513, and
volume sum scores 4.927 versus 4.742. This last check uses results to
select games and serves only as a sensitivity check.

## Sharing opportunities and checking fantasy scores

**Derived.** For the player with the most projected targets, then separately
the most projected carries, take his projected fraction p of the club total.
Given the actual total n, compare a binomial share with a beta-binomial
share of the same mean. Fit the latter's intraclass correlation as the sum
of (player count minus np) squared less np(1-p), divided by the sum of
n(n-1)p(1-p), omitting p = 1. Score as above through k = 99. On 1,448
test rows, the gain was larger for carries (correlation .0695, score 2.265
to 2.214) than targets (.0105, 1.510 to 1.506). This isolates allocation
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
| Own WR | .38 | .390 | .337 | 706 |
| Own TE | .27 | .263 | .273 | 318 |
| Opposing D/ST | -.63 | -.540 | -.610 | 72 |
| Opposing QB | .28 | .315 | .173 | 246 directed |

**Untested.** These are checks for a joint draw. They do not establish
a causal sequence, whether drives or plays improve on drawing totals,
or whether a complete simulation beats correlated player draws on fantasy
matchups. Multiple pairs share games, and the small defense sample ranges
from -.436 to -.730 by test season.
