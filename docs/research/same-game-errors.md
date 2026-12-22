# Same-game projection errors and box-score constraints

**Status.** Dated research, December 22, 2026. This record authorizes no feature.

**Observed.** The December 20 reads used the public ESPN PPR player pool and pro schedules described in [the projection study, section 1](espn-projection-accuracy.md#1-the-reads) and [the fetch instructions](../../tools/espn-projection-model/README.md). The stored lines describe the last available projection. They can be rewritten after kickoff. The [calculation](../../tools/espn-projection-model/README.md#same_gamepy) runs separately on 2018 to 2021, 2022 to 2025, and the first 14 weeks of 2026. It omits the cancelled Buffalo at Cincinnati game and 2023 week 1 as in the study.

## Which players miss together?

**Derived.** The first column of estimates reconstructs [section 8](espn-projection-accuracy.md#8-win-probability). Both periods had 38 pair types with at least 200 observations. The largest reported links mostly persist. The QB and opposing defense move less strongly against each other in the later sample.

| Pair | Side | 2018 to 2021 pairs | Correlation ± SE | 2022 to 2025 pairs | Correlation ± SE |
|---|---|---:|---:|---:|---:|
| QB and D/ST | Opposing | 336 | -0.623 ± 0.033 | 318 | -0.518 ± 0.042 |
| K and D/ST | Opposing | 421 | -0.381 ± 0.036 | 332 | -0.321 ± 0.042 |
| QB and WR | Same | 1,698 | +0.379 ± 0.018 | 1,722 | +0.379 ± 0.021 |
| RB and D/ST | Opposing | 1,412 | -0.296 ± 0.023 | 1,487 | -0.297 ± 0.026 |
| QB and QB | Opposing | 301 | +0.282 ± 0.061 | 302 | +0.290 ± 0.057 |
| WR and D/ST | Opposing | 1,309 | -0.268 ± 0.022 | 1,331 | -0.294 ± 0.023 |
| QB and TE | Same | 680 | +0.274 ± 0.032 | 717 | +0.310 ± 0.037 |
| K and D/ST | Same | 648 | +0.216 ± 0.037 | 669 | +0.197 ± 0.042 |
| WR and WR | Same | 1,085 | -0.019 ± 0.031 | 970 | +0.035 ± 0.035 |

Within each week rank positive projections among players with a result beyond the team outcome. Stat 210 alone counts as an appearance on a result and as a placeholder on a projection. Take 40 each at RB and WR and 16 each at QB, TE, K, and D/ST. Pair each two players in a scheduled game once. Position ID orders different positions and descending projection orders like positions, with player ID breaking ties.

Correlate actual minus projected applied points divided by the square root of projected points floored at five. A fixed spread multiplier per position cancels from Pearson correlation. The earlier published values are rounded and the underlying pair list was unavailable. For example, opposing QB and D/ST were reported at -0.63. Standard errors use a delete-one-week jackknife over contributing season-weeks, keeping every game and its pairs together. This does not account for repeated players across weeks. Appearance conditioning omits inactive players, and the recording of scoreless appearances changed over time.

## What produces the links?

**Derived.** Split each standardized miss into components. Divide each cross-component covariance by the product of the two total standard deviations. The contributions then sum to the reported correlation. These are associations, with no causal interpretation.

- In 2022 to 2025, QB and WR touchdown credits together accounted for +0.112 of +0.379. Yardage with yardage added +0.074, QB touchdowns with WR yards +0.067, and QB yards with catches +0.040. A shared touchdown alone misses most of the link.
- Against the opposing D/ST, QB touchdowns with the points-allowed and yards-allowed tiers contributed -0.122 and -0.110. QB yards with the yards-allowed tiers added -0.109, and interceptions and lost fumbles with defensive takeaways -0.089.
- For a kicker and his own defense, field-goal scoring with takeaways contributed +0.070 of +0.197. Against the other defense, extra points with points allowed contributed -0.062. All scoring outside the named groups stays in the residual so the pieces reconcile to the actual applied totals.

**Derived, opportunity shares.** For each team take the two WRs with the most projected targets and the two RBs with the most projected carries, separately. Both need a positive projected count and a result row. A recorded inactive row contributes zero. Multiply each player's projected fraction of the entire team's count across positions by the recorded team count. The difference from the original projection is the volume contribution. The player's recorded count less this fixed-share count is the share contribution. The same covariance calculation now uses unscaled count errors.

| 2022 to 2025 | Pairs | Volume with volume | Share with share | Both cross terms | Total ± SE |
|---|---:|---:|---:|---:|---:|
| WR targets | 2,142 | +0.265 | -0.135 | -0.057 | +0.073 ± 0.024 |
| RB carries | 2,139 | +0.281 | -0.422 | +0.022 | -0.119 ± 0.023 |

The earlier totals were +0.050 ± 0.024 and -0.148 ± 0.022. Shared opportunities and competition for them pull in opposite directions. A small total correlation can hide both.

## When the totals cannot agree

**Observed.** In 2026 week 9, player 4429615 had the following fields in the stored projection. The result placed him on club 33.

```json
{"42":76.80282581,"43":-0.05282361,"53":5.694450537,"58":8.976658376}
```

**Derived.** Team passing and receiving TDs both sum to 0.49311. Setting the negative value to zero in isolation makes receiving TDs sum to 0.54593361. [The recovered receiving formula](espn-projection-model.md#2-what-the-weekly-projection-is) allows a negative rate. The sums cannot identify an intended nonnegative allocation. There were zero, 16, and 12 negative receiving TD projections in the three samples, respectively.

**Derived.** Count each scheduled offense with projected pass attempts and an opposing D/ST projection. Sum all passers, including trick plays on results, and all receiving lines. Compare interceptions and sacks with the opposing D/ST alone. The counts below use an absolute gap over 0.1 in the stat's own units to set aside small rounding differences. They describe the supplied rows, including any omissions.

| Comparison (stat IDs) | 2018 to 2021 of 2,080 | 2022 to 2025 of 2,138 | 2026 of 416 | 2022 to 2025 results unequal |
|---|---:|---:|---:|---:|
| Completions and catches (1, 53) | 178 | 91 | 23 | 37 |
| Passing and receiving yards (3, 42) | 185 | 94 | 25 | 38 |
| Passing and receiving TDs (4, 43) | 37 | 17 | 4 | 9 |
| Interceptions thrown and caught (20, 95) | 0 | 1 | 0 | 0 |
| Sacks taken and credited (64, 99) | 1 | 1 | 9 | 6 |

Use the same-week result's club, falling back to the projection's club when present, and the encoded club for D/ST. The three periods left 73, 26, and one projection lines outside the schedule. Four later-period offenses lacked a required input. Even dropping entire weeks with any unplaced line leaves 75 passing-yard discrepancies in 1,814 later-period offenses. Lowering the threshold to 0.01 on all 2,138 gives 94 yardage discrepancies and 70 TD discrepancies. Result discrepancies count any difference. The public pool can itself fail to reconstruct a complete box score. An unlisted player, an incorrectly placed line, and a conflicting forecast can produce the same gap.

**Untested.** The reads cannot establish which side of each disagreement was more informative at kickoff. No line was repaired for these measurements. The evidence concerns dependence and feasibility, with no simulation or choice of forecast here.
