# What players in one NFL game share

**Research date** December 20, 2026

**Status** Dated observations supporting the [joint draw experiment](nfl-game-draw.md). This record authorizes no feature.

The [same-game error study](same-game-errors.md) reports correlations and splits both players' errors into scoring components. This calculation measures the spread of a pair's sum and difference, then uses the full clubs to measure drives, workloads, and disagreements between inputs to the draw.

**Derived.** A quarterback's link to his own wide receivers held at +0.38 in two four-season samples. His link to the defense facing him was negative in both, with more uncertainty about its size. In the later sample, putting that quarterback and defense on the same fantasy team cut their combined error from an independence estimate of 9.94 points to 6.99. Putting them on opposite teams raised the error in the margin to 12.19. These are standard deviations for the pair alone.

## 1. Reads and sample

**Observed.** The [weekly PPR pool read](espn-projection-accuracy.md#1-the-reads) for each season from 2018 through 2025, plus ESPN's schedule and [nflverse play by play](https://github.com/nflverse/nflverse-data/releases/tag/pbp). The schedule request, with the same host as the pool, follows.

```http
GET /apis/v3/games/ffl/seasons/{season}?view=proTeamSchedules_wl
Host: lm-api-reads.fantasy.espn.com
```

One stored projection illustrates a limit on the draw. These are the `stats` of Elijah Moore (4372414), 2024 week 18, source 1, split 1, `appliedTotal` 8.48473797.

```json
{"42":46.74781205,"43":-0.017067658,"44":-0.002871147,"45":0.005498981,"46":0.003593584,"47":9.0,"48":4.0,"49":2.0,"50":1.0,"53":3.979838585,"56":0.080267325,"57":0.00248,"58":6.861748544,"60":11.7461578,"61":46.74781205,"62":-0.002871147,"63":0.000248,"67":0.056447838,"68":0.056447838,"71":0.031610789,"72":0.031610789,"73":0.031610789,"210":1.0,"213":2.121648517}
```

**Derived.** The receiver has 6.86 targets (58), 3.98 catches (53), and a negative expected number of receiving touchdowns (43). No draw of nonnegative counts has that mean. There were 16 such receiving lines, one in 2022, 13 in 2023, and two in 2024. This finding holds without assigning a single player to a club.

**Method.** [Reproduction commands and code](../../tools/espn-projection-model/README.md#gamespy). The player analysis uses ESPN's stored weekly points, result less projection, for appearances in the six fantasy positions. A result with a stat beyond 155 to 157 and 210 counts, as does a played game (210) with no other production. A projection with only 210 does not. Omit 2023 week 1 and the abandoned Buffalo game at Cincinnati. This recovers the accuracy study's 54,517 player-weeks, 26,629 in 2018 to 2021 and 27,888 in 2022 to 2025. A stored projection can change after kickoff, and conditioning on an appearance excludes absences. See [the recorder comparison](espn-projection-model.md#1-the-reads-and-definitions).

## 2. How far the links carry

**Derived.** Each week take the top 16 at QB, TE, K, and D/ST and 40 at RB and WR by projection among those appearances. Use the club on the result and the opponent on the schedule. Each unordered pair in a game counts once. For two players at the same position the higher projection comes first, breaking ties by lower player id. Divide each error by the square root of the larger of five and the projection. A further divisor constant within position cancels from Pearson's correlation.

The first column of figures is from [the accuracy study, §8](espn-projection-accuracy.md#8-win-probability). The next two give the new calculation and pair counts. The last column gives approximate 95% intervals on the later correlation, using 1.96 times the jackknife standard error from dropping one whole week at a time. This keeps pairs sharing a player together. It allows neither for dependence across weeks nor for testing many pairs.

| Pair | Relation | Earlier report | 2018 to 2021 | 2022 to 2025 | Later interval |
|---|---|---:|---:|---:|---:|
| QB and D/ST | Opponents | -0.63 | -0.623 (336) | -0.518 (318) | -0.601 to -0.435 |
| K and D/ST | Opponents | -0.39 | -0.381 (421) | -0.321 (332) | -0.403 to -0.239 |
| QB and WR | Teammates | +0.38 | +0.379 (1,698) | +0.379 (1,722) | +0.338 to +0.420 |
| RB and D/ST | Opponents | -0.30 | -0.296 (1,412) | -0.297 (1,487) | -0.348 to -0.246 |
| QB and QB | Opponents | +0.28 | +0.282 (301) | +0.290 (302) | +0.179 to +0.401 |
| WR and D/ST | Opponents | -0.27 | -0.268 (1,309) | -0.294 (1,331) | -0.339 to -0.248 |
| QB and TE | Teammates | +0.27 | +0.274 (680) | +0.310 (717) | +0.237 to +0.383 |
| K and D/ST | Teammates | +0.21 | +0.216 (648) | +0.197 (669) | +0.114 to +0.280 |
| WR and WR | Teammates | Near zero | -0.019 (1,085) | +0.035 (970) | -0.035 to +0.104 |

The eight reported coefficients reproduce within 0.01. The last decimal differs for three and the reason is unresolved. The QB against D/ST change of +0.105 is about two standard errors (0.033 and 0.042 for the two periods, 0.054 for the difference assuming independent periods). Including each club's highest projected appearing QB against any projected D/ST gives -0.602 (2,080 pairs) and -0.543 (2,137). The direction holds across the pools. A permanent change in strength is uncertain.

**Derived.** To split a correlation, take the covariance of the first player's scaled error with each part of the second player's scaled error and divide by the product of the two full standard deviations. The parts add to the correlation before rounding. They describe the scoring arithmetic and do not identify causes.

| Second player's scoring terms against the QB | 2018 to 2021 | 2022 to 2025 |
|---|---:|---:|
| Own WR, catches / yards / touchdowns / rest | +0.072 / +0.156 / +0.151 / 0.000 | +0.074 / +0.145 / +0.158 / +0.002 |
| Opposing D/ST, points / yards allowed tiers | -0.170 / -0.194 | -0.181 / -0.215 |
| Opposing D/ST, sacks / interceptions | -0.068 / -0.106 | -0.054 / -0.079 |
| Opposing D/ST, recoveries / touchdowns / rest | -0.027 / -0.053 / -0.007 | -0.001 / +0.009 / +0.003 |
| Own kicker, field goals including misses / extra points / rest | -0.114 / +0.187 / -0.001 | -0.145 / +0.163 / 0.000 |

The two defensive tiers together contribute more in the later sample even as the overall link weakens. The kicker's two terms nearly cancel. For teammates at QB and WR the later combined error has a standard deviation of 13.34 points against 11.37 with covariance removed. Their difference has a standard deviation of 8.99. As in the opening example, these use unscaled point errors on the same pairs and remove covariance by adding the two marginal variances.

## 3. The two sides of the box score

**Method.** Sum all individual lines, including backups and players outside the weekly cut, keeping each D/ST separate. Assign projections as in the [projection model](espn-projection-model.md#6-nine-stored-seasons), by the result that week or the nearest result in the season, earlier first on ties. Unplaced players cannot enter a club total. Drop the game from this section and §4 if either side lacks projected pass attempts or field goal attempts. That costs four games in the early period and seven in the later one. The remaining 1,036 and 1,064 games contribute both sides. Moves between clubs, stale projections, and missing lines can all affect totals.

The [accounting audit](same-game-errors.md#when-the-totals-cannot-agree) uses the same week's result or projection for club membership and checks one offense at a time against the opposing defense. Here the nearest result can supply a missing club, both offenses must qualify, and the discrepancy threshold in §4 is 0.01. The later sample therefore has 2,128 offenses, compared with 2,138 in the audit. The draw applies an additional balance screen to these inputs.

**Derived.** Each row measures actual less projected except drives, which are counts. Count each nflverse `fixed_drive` once per regular-season game for its first nonempty `posteam`, including possessions beginning with a kickoff. Plays are attempts plus carries plus sacks. The last two columns correlate the home and away values in the same game. The middle 80% runs from the 10th to the 90th percentile.

| Measure | Early SD | Later SD | Later middle 80% | Early correlation | Later correlation |
|---|---:|---:|---:|---:|---:|
| Drives | 1.659 | 1.637 | 9 to 13 | +0.835 | +0.836 |
| Plays | 8.524 | 8.355 | -11.456 to 10.000 | -0.475 | -0.514 |
| Pass attempts | 8.154 | 7.618 | -9.926 to 9.035 | -0.262 | -0.176 |
| Carries | 7.396 | 7.273 | -9.384 to 9.639 | -0.581 | -0.554 |
| Passing yards | 74.573 | 68.587 | -92.684 to 80.143 | +0.113 | +0.117 |
| Rushing yards | 48.938 | 48.820 | -60.464 to 61.380 | -0.226 | -0.244 |
| Passing TDs | 1.155 | 1.112 | -1.324 to 1.550 | +0.166 | +0.163 |
| Rushing TDs | 0.942 | 0.933 | -1.022 to 1.298 | -0.044 | +0.009 |
| Field goals made | 1.179 | 1.234 | -1.639 to 1.488 | -0.003 | -0.081 |
| Extra points made | 1.417 | 1.372 | -1.647 to 1.818 | -0.028 | +0.027 |
| Interceptions thrown | 0.939 | 0.883 | -0.870 to 1.269 | -0.105 | -0.095 |
| Fumbles lost | 0.710 | 0.697 | -0.569 to 0.564 | -0.053 | -0.036 |
| Sacks taken | 1.693 | 1.733 | -1.982 to 2.476 | -0.072 | -0.077 |

The clubs' drive counts move together while their play counts tend to miss in opposite directions. Within a club the correlation of errors in attempts and carries was -0.391 and -0.359. Passing plus rushing touchdowns went with made extra points (+0.831 and +0.850) and against made field goals (-0.224 and -0.269).

## 4. Sharing a total and preserving each mean

**Derived.** Give an allocation the actual club total N. For each player let p be his share of the projected total. Under independent assignment of each opportunity the expected squared miss from Np is Np(1 - p). Sum actual squared misses across players and clubs and divide by the sum of those expectations. Keep a player who had no projected share at p = 0, and a projected player with no recorded opportunities at zero actual.

| Opportunities | Early ratio | Later ratio | Later opportunities with zero projected share | Later ratio excluding clubs with any such opportunity |
|---|---:|---:|---:|---:|
| Targets | 1.57 | 1.48 | 1,516 of 66,880 | 1.39 (1,337 club-games) |
| Carries | 2.94 | 2.79 | 2,236 of 57,377 | 2.14 (1,257 club-games) |

Even the restricted sample shows more variation than independent assignment allows on average. The comparison includes changes of role and availability. It does not isolate the spread for a player known to finish a game. Where N itself varies, the mean of N times a random share equals the product of their means plus their covariance. Preserving the two means alone gives no guarantee about the player's mean.

**Derived.** If two totals agree in every draw, their expectations must agree. The table counts projected gaps above 0.01 in the stat's own units, allowing for rounding. It compares the lines as placed, without repairing any. The last row checks ESPN's projected sack yardage convention.

| Compared totals | Early, of 2,072 | Later, of 2,128 |
|---|---:|---:|
| Completions and catches | 286 | 91 |
| Passing and receiving yards | 290 | 91 |
| Passing and receiving TDs | 245 | 67 |
| Interceptions thrown and opposing D/ST interceptions | 17 | 2 |
| Sacks taken and opposing D/ST sacks | 21 | 5 |
| Individual fumbles lost and opposing D/ST recoveries | 1,893 | 1,973 |
| Passing plus rushing yards less 6.5 per sack and opposing D/ST yards allowed | 173 | 34 |

For instance, in 2025 week 1 Atlanta's passers projected for 0.804553512 and 0.007959689 interceptions. Tampa Bay projected for exactly their sum, 0.812513201. Atlanta's players projected for 0.504910411 lost fumbles against 0.579605780 recoveries for Tampa Bay. A recovery can include a play outside the listed offense, so the gap alone does not establish an ESPN error. It rules out equating those two particular totals on every draw while preserving both means.

## 5. Conflicting predictors

**Derived, December 21, 2026.** In 14 of the 16 negative cases the sum of projected passing TDs minus all the other projected receiving TDs reproduces the negative value within 0.000001. That leaves no positive rate to recover by subtraction. It does not reveal the denominator, the intended share, or the order in which ESPN constructed the line.

On all projected defenses, multiply each points-allowed band by its lowest possible score (0, 1, 7, 14, 18, 22, 28, 35, 46) and add. That lower bound exceeded the projected points allowed (120) by more than 0.01 on 75 of 2,080 early lines and 306 of 2,142 later lines. Interpreting the bands as probabilities and preserving both forecasts is impossible there.

**Derived.** Rank the club-games from §3 within each period by absolute disagreement between projected individual fumbles lost and projected opposing recoveries. Predict recorded individual fumbles lost. Root mean squared errors are in fumbles.

| Period and sample | Club-games | Individual sum | Opposing defense | Equal average |
|---|---:|---:|---:|---:|
| Early, all | 2,072 | 0.7104 | 0.7099 | 0.7081 |
| Early, largest tenth | 207 | 0.6921 | 0.7106 | 0.6923 |
| Later, all | 2,128 | 0.6978 | 0.7019 | 0.6981 |
| Later, largest tenth | 213 | 0.7351 | 0.7374 | 0.7287 |

The average's small advantage in the later tail did not repeat in the early tail. The two sources can also count different events. These results do not establish one preferred blend.

**Untested.** These results cover the stored PPR template. The drive count has not been reconciled to ESPN's internal drive table. There is no test here of a simulated lineup, matchup calibration, other scoring systems, or how to reconcile incompatible projections.
