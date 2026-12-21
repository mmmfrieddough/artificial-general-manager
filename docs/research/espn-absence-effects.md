# Who gains when ESPN withdraws a projection?

**Research date:** December 21, 2026.

**Status:** Dated observations for #845. This is an exploratory comparison of ESPN projections. It authorizes no feature.

**Derived.** In 30 revisions that removed a second back, the top back gained a median 0.68 PPR points. In 18 of those revisions a previously unprojected back took some work. The share an individual backup received in his last promotion was also an unreliable guide by itself. Both results matter when comparing bench holds.

## Inputs

**Observed.** The public PPR pool and schedule reads were the ones in [the weekly accuracy study](espn-projection-accuracy.md#1-the-reads) and [the projection model](espn-projection-model.md). The request for each season from 2018 through 2026 was:

```http
GET /apis/v3/games/ffl/seasons/{season}/segments/0/leaguedefaults/3?view=kona_player_info
Host: lm-api-reads.fantasy.espn.com
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}
```

The weekly rows have statSplitTypeId 1. Source 1 gives ESPN's last projection and source 0 the result and the club. For example, for player 4259545 in week 14 of 2026 the result had proTeamId 3 and empty stats. Player 4608686 on that club had 21 carries (23) and two targets (58). A zero total alone does not establish an absence.

The second source was the 2026 projection recorder log described in [the projection model](espn-projection-model.md), read through December 5 with the same reconstruction of the club and PPR points at each poll. The log preserves changes within a week that stored seasons cannot show. All ranks below are by positive projected points within an NFL team and position. The offense here is QB, RB, WR, and TE.

## 1. Repeated promotions

**Derived.** Compare consecutive games of the same club through week 17, through week 14 for 2026. Require a projected quarterback over ten attempts in both games. The previous leader played and now has a result for the club but no positive projection and no appearance. The new leader played, had a positive projection in the previous game, and is the player being estimated. A result with only team outcomes does not count as playing. A games-played flag counts as playing even without a touch. The cancelled 2022 Buffalo game is excluded.

For a repeat, the same replacement must already have led the position and played for the same team that season while the same leader was absent, before the reference game. This separates new spells from consecutive weeks out. The most recent such game can be the end of a long absence. There were 51 repeat RB promotions, 41 WR, and 36 TE. The actual replacement was second in the reference game in 44, 34, and 30 respectively. The calculation assumes the replacement is known.

For each season held out, refit the [first-week share equations](espn-projection-model.md#10-the-backup-promotion-rebuilt-on-the-model) by least absolute deviations on the other seasons, including non-repeats. The full pools were 259 RB, 236 WR, and 205 TE. Compare those estimates on repeats with the last promoted share and a halfway move from the estimate toward that share. Measure absolute error in percentage points of team targets or designed rushes.

| Share | Refit | Last promotion | Halfway |
|---|---:|---:|---:|
| RB targets | 1.94 | 2.24 | 1.84 |
| RB carries | 7.71 | 8.53 | 7.10 |
| WR targets | 1.66 | 2.16 | 1.53 |
| TE targets | 1.62 | 1.49 | 1.42 |

**Derived, diagnostic only.** Put those shares through the first-week line rebuild. Use the event week's final club inputs in every column, the fallback split of touchdowns by the prior rushing to passing ratio, and no floor. These are mean absolute misses against ESPN's PPR projection. The last column gives the middle 95% of 4,000 resamples of seasons with replacement for the change in mean error, halfway minus refit, keeping paired errors together.

| Position | Refit | Last promotion | Halfway | Change interval |
|---|---:|---:|---:|---:|
| RB | 1.43 | 1.69 | 1.33 | -0.216 to +0.030 |
| WR | 1.00 | 1.18 | 0.87 | -0.356 to +0.040 |
| TE | 0.90 | 0.84 | 0.79 | -0.259 to -0.001 |

The halfway move toward the mean of all earlier promotions missed by 1.36, 0.89, and 0.84 respectively. No share comparison of halfway against refit excluded zero under the same resampling. The one points interval just clear of zero is among several comparisons. The estimates use published event inputs after the ruling, which can include information unavailable beforehand. This is evidence for showing prior roles, with no reliable choice of weight for a live estimate.

## 2. The whole offense at the revision

**Derived.** For weeks 5 to 12 of 2026, replay the weekly lines in poll order. Keep the latest club per player and week. A move to another club or free agency removes the old line before the comparison and does not count as a withdrawal. For each club and target week compare the last state before a poll with the state after applying every change in that poll. Keep withdrawals of positive projections in the seven days before kickoff where each withdrawn player had an empty result on that club, and require a positive QB projection on both sides. Count a poll with two or more withdrawals for the same club and week once, separately. There were 244 such revisions. They can include unrelated edits and repeat withdrawals. A poll that also updated other teams stays in the sample.

For each position, take the highest projected player remaining from before the poll. A new entrant does not qualify. These are median changes in PPR points, with selected roles shown.

| Removed | Revisions | Remaining RB | Remaining WR | Remaining TE |
|---|---:|---:|---:|---:|
| RB1 | 21 | +5.16 | +0.04 | +0.02 |
| RB2 | 30 | +0.68 | -0.02 | -0.01 |
| RB3 | 20 | 0.00 | 0.00 | 0.00 |
| WR1 | 18 | +0.07 | +1.64 | +0.55 |
| WR2 | 18 | +0.02 | +0.28 | +0.05 |
| TE1 | 10 | +0.03 | +0.07 | +1.88 |
| QB1 | 19 | -0.13 | -0.48 | -0.22 |
| Multiple | 13 | +0.20 | +0.49 | +0.44 |

The 30 RB2 revisions cover 29 club-weeks. In 21 the lead back gained over 0.05 points, in five he lost over 0.05, and four were within 0.05. His median changes were +0.37 carries and +0.23 targets. In week 7 Chicago withdrew Kyle Monangai, raised D'Andre Swift from 14.93 to 16.28, and added Roschon Johnson. In week 11 Tennessee withdrew Tyjae Spears and Tony Pollard stayed at 20.81 to the cent.

| Removed | Revisions with a newly projected back getting work | Mean carries plus targets withdrawn | Mean given to new backs | Mean change for previously projected backs below the top remaining back |
|---|---:|---:|---:|---:|
| RB1 | 17 of 21 | 17.56 | 6.51 | +1.76 |
| RB2 | 18 of 30 | 8.11 | 3.97 | +1.07 |
| RB3 | 3 of 20 | 3.09 | 0.94 | +0.38 |

These means include zeros. The differences need not sum to the leading back's gain. Club totals and other positions can change too.

### Does a simple allocation beat leaving the others alone?

**Derived.** Hold each week out. In the other weeks take the median of each survivor's points change divided by total points withdrawn, grouped by removal as above, survivor position, and rank among survivors before the edit (first, second, or deeper). Apply that fraction to the held-out withdrawal, using zero where the group is empty. Compare with a zero change. Every previously projected survivor counts once per revision, including QBs. Newly projected players are counted separately because the rule cannot name them.

| Removed | Survivor rows | New rows | Mean absolute error unchanged | With fraction |
|---|---:|---:|---:|---:|
| RB1 | 220 | 20 | 0.815 | 0.431 |
| RB2 | 293 | 20 | 0.311 | 0.292 |
| RB3 | 211 | 3 | 0.120 | 0.121 |
| WR1 | 182 | 14 | 1.081 | 0.633 |
| WR2 | 185 | 12 | 0.674 | 0.518 |
| TE1 | 108 | 6 | 0.776 | 0.545 |
| QB1 | 193 | 18 | 0.367 | 0.347 |
| Multiple | 117 | 18 | 1.508 | 0.997 |

For the RB1 when the RB2 drops out, the mean miss fell from 1.114 to 0.928. Resampling the eight weeks as blocks 3,000 times, keeping the fitted predictions fixed, put the middle 95% of the paired difference at -0.424 to +0.058. For the WR1 losing a WR2 it went from 0.358 to 0.316 (-0.118 to +0.036). The TE1 losing a WR1 went from 0.604 to 0.385 (-0.354 to -0.014), and the WR1 losing a QB1 from 0.800 to 0.640 (-0.377 to -0.001). These last two comparisons are promising but exploratory across many roles and at most eight weeks. Multiple withdrawals also pool quite different combinations.

The test predicts the simultaneous revision conditional on who disappears. It does not predict who will disappear, separate the effect of other updates, or enforce consistent team totals. In particular, a fraction of PPR points does not give carries, targets, or an estimate under another scoring system.

## 3. Looking beyond the next game

**Derived.** For each club in weeks 6 to 12, take the last recorded target-week lines available 36 hours after the scheduled kickoff of its previous game, then repeat from one game earlier. Require a snapshot after club assignments were first recorded and before the next kickoff. This excludes two early week 6 snapshots for Kansas City and Cleveland that would use later club information. Require a passer projected over ten attempts at the reference game and in the snapshot. Keep cases where the snapshot's leader was projected for the reference game, has an empty result and no positive projection in the target game, and has a projected teammate behind him in the snapshot. Run the first-week rebuild for the snapshot's number two with the stored reference projection and box score, the target snapshot, the opposing defenses' projected points allowed where available, and the ordinary projection as a floor.

| Games ahead | Position | Correct replacement / cases | Mean PPR miss when correct | Mean miss across all cases | All cases, unchanged |
|---|---|---:|---:|---:|---:|
| 1 | RB | 4 / 7 | 1.35 | 4.36 | 6.52 |
| 2 | RB | 11 / 14 | 1.79 | 3.18 | 5.16 |
| 1 | WR | 7 / 10 | 1.21 | 2.25 | 2.00 |
| 2 | WR | 13 / 18 | 0.71 | 1.99 | 2.81 |
| 1 | TE | 5 / 6 | 0.57 | 0.80 | 2.51 |
| 2 | TE | 7 / 9 | 1.12 | 1.25 | 2.13 |

Correct means the player led his position in ESPN's final lines. The error always follows the named player, including a zero for no projection. These are different samples because a ruling already priced by the nearer snapshot is absent from that sample. The shipped coefficients include these weeks in their fit. The replay checks how the horizon and choice of player matter, without establishing new range coverage.

**Untested.** The numerical effects on the entire offense need an independent period of revisions, including newly projected players, to test share allocation against leaving projections alone. The repeat-promotion comparison needs pre-ruling inputs and separate checks for returning starters, changes in the supporting cast, and continued absences. Neither the optimal weight for a past role nor a rule for overlapping absences is settled.
