# Does a back get his old role back when the starter sits again?

**Research date:** December 21, 2026.

**Status:** Exploratory evidence for #850. This authorizes no change to projections or the season simulation.

**Derived.** A quiet game was a warning about who would replace the starter, especially without a previous stint in that role. A backfield that usually fed one player tended to keep doing so, but that alone did little to identify the beneficiary. The most promising guide to how much of the work he would get was how closely his earlier promoted shares agreed. That finding rests on 14 cases selected during exploration.

## What was observable

**Observed.** The [PPR pool](espn-projection-accuracy.md#1-the-reads) and pro team schedules covered 2018 through 2026. Both reads used the same host.

```http
GET /apis/v3/games/ffl/seasons/{season}?view=proTeamSchedules_wl
Host: lm-api-reads.fantasy.espn.com

GET /apis/v3/games/ffl/seasons/{season}/segments/0/leaguedefaults/3?view=kona_player_info
Host: lm-api-reads.fantasy.espn.com
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}
```

One result for Kenneth Walker III (4567048) in 2026:

```json
{"appliedTotal":0.0,"externalId":"401873058","id":"01401873058","proTeamId":12,"scoringPeriodId":10,"seasonId":2026,"statSourceId":0,"statSplitTypeId":1,"stats":{}}
```

In that game Emmett Johnson's result included 22 carries (23) and seven targets (58). An opportunity here is a carry or a target. Weekly source 1 holds ESPN's last projection and source 0 the result. The result supplies the club even when the player sat.

**Derived.** Use consecutive club games through week 17, through week 14 in 2026. Exclude the cancelled 2022 Buffalo game. Each week requires a QB projected for over ten attempts and an RB with positive projected points. Rank RBs by those points. The previous game's leader played, then had a result for the club with no appearance and no positive projection. Stats beyond team outcomes (155 to 157) count as playing, including a games-played flag. Missing results do not establish absence. The pool omits many no-stat appearances in 2018 and most of 2021.

Two samples answer different questions. They overlap and are never pooled.

- **Known replacement, 259.** Take the new projected leader if he played and had a positive projection for that club in the previous game. He need not have played in the previous game. This measures the share calculation assuming the right player was named.
- **Picked in advance, 308.** Take the previous game's second RB, counting missing work or a missing projection as zero for that club even if he moved or had no result. In 224 cases he played and led the new projections. This is a repeatable choice from stored lines. The live tool can instead use the upcoming depth order or a named player.

A prior game counts when the same candidate played and led the club's RB projections while that same starter sat earlier in the season. The starter played in the reference game, so the event is a new absence. Consecutive prior games count separately. Early games can precede the starter's first lead.

## Who takes over?

**Derived.** Split the 308 picks at the 24% cutoff from the [original promotion study](espn-backup-promotion.md#6-what-a-tuesday-can-tell). The share is the candidate's fraction of the club's actual RB opportunities in the reference game. The last column includes zeros.

| Previous share | Prior games in role | Played and led ESPN's projections | Mean actual opportunities in the new game |
|---|---|---:|---:|
| At most 24% | None | 38 of 88 | 8.44 |
| At most 24% | One or more | 10 of 11 | 14.55 |
| Above 24% | None | 142 of 169 | 15.51 |
| Above 24% | One or more | 34 of 40 | 14.90 |

At cutoffs of 20% and 30%, the low-share group with history went 7 of 8 and 11 of 14, against 29 of 74 and 54 of 109 without it. Restricting the low-share comparison to candidates who played in the new game gives 10 of 11 against 38 of 74. Only three of the 11 backs in the second row reached 20 opportunities. History was more informative about being first in line than about getting a large workload.

A logistic regression on the two players' previous projected shares of RB opportunities gave a Brier score of 0.185 for playing and leading, leaving out each season in turn. Adding the candidate's actual share lowered it to 0.163. Adding any prior experience and its interaction with actual share lowered it to 0.159. The middle 95% of paired differences for this last step ran from -0.009 to +0.003. The small subgroup offers a hypothesis, not a calibrated probability.

**Derived.** For the 260 picks with at least four earlier club games with RB work, measure concentration by averaging the busiest back's actual share of RB opportunities in each earlier game, whoever he was.

| Prior concentration | Cases | Busiest back's mean share in new game | Chosen back's mean share | Chosen back's mean opportunities |
|---|---:|---:|---:|---:|
| Under 60% | 84 | 65.5% | 49.4% | 13.79 |
| 60% to under 70% | 93 | 67.8% | 48.6% | 12.74 |
| At least 70% | 83 | 72.3% | 51.2% | 12.67 |

Through week 14 of 2026 Kansas City ranked first of 32 at 85.2% and Baltimore eleventh at 71.1%. They averaged 29.0 and 28.2 RB opportunities. Pooling opportunities across games, Walker took 241 of 292 when active. Johnson took 77 of 85 in weeks 10 to 12 without him. Those three games are one stretch. Baltimore had no comparable absence of Derrick Henry in that span.

## How much work?

**Derived.** For each held-out season, refit the [first-week equations](espn-projection-model.md#10-the-backup-promotion-rebuilt-on-the-model) on known replacements from the other seasons. Fit each share by least absolute deviations with an intercept, the starter's and candidate's projected shares in the reference game, and the candidate's observed share in that game. Bound estimates at 0 and 100%. ESPN shares use team targets and inferred designed rushes. Observed shares use team targets and carries by players without a QB pass attempt. Errors below are means of absolute misses in percentage points.

| Inputs on 259 known replacements | ESPN carry share | ESPN target share |
|---|---:|---:|
| Starter's projected share alone | 8.58 | 2.42 |
| Both projected shares | 7.54 | 1.63 |
| Both plus the last game | 7.43 | 1.45 |
| Both plus mean observed share over up to three recent games | 7.51 | 1.47 |
| Both plus the last game and team concentration | 7.35 | 1.40 |

In the three-game comparison take the latest games with the same projected leader playing and the candidate projected. Count no recorded usage as zero. Removing the last game increased target error by 0.18 (middle 95% +0.09 to +0.27) and carry error by 0.11 (-0.17 to +0.38). For actual opportunity counts, a separate fit on the two projected shares of RB work and the candidate's last actual opportunity count missed by 5.32 opportunities with that count and 5.29 without it. The case for the last game is strongest for ESPN's targets.

### Does the backup's ordinary role still help given his history?

**Derived.** Refit on the same training sets with the starter's projected share, prior team concentration, any prior game in the role, the mean observed share in those prior games (zero without history), and an indicator for the same other backs as in the last promotion (defined below, zero without history). Add the candidate's projected share from the reference game, then his actual share in it. Test on the picks made in advance. The second group is part of the first.

| Prior games | Share | Context alone | Add ordinary role | Also add last game |
|---|---|---:|---:|---:|
| At least one (51) | Carries | 10.98 | 10.20 | 10.31 |
| At least one (51) | Targets | 2.84 | 2.65 | 2.60 |
| At least two (32) | Carries | 10.43 | 9.99 | 9.72 |
| At least two (32) | Targets | 2.83 | 2.68 | 2.52 |

Every interval for those incremental changes included zero. Adding the mean prior projected share to the context also changed the result. In the 32, ordinary role still lowered carry error from 10.50 to 10.10 but raised target error from 2.65 to 2.77. The sample leaves the independent contribution of each input uncertain.

### When does the prior workload help?

**Derived.** Compare the refitted equations with moving each share halfway toward ESPN's last promoted share for that pair. Each cell gives baseline then halfway. The PPR check uses only the reference game's club lines as both weeks, no defense adjustment, the prior TD split, and no floor. It measures the consequence of changing shares while holding the offense fixed. It cannot reproduce a live estimate with its upcoming matchup.

| Choice and history | Cases | Carry share error | Target share error | PPR error |
|---|---:|---:|---:|---:|
| Known, at least two prior games | 31 | 8.46 to 7.52 | 2.02 to 1.92 | 1.52 to 1.52 |
| Picked in advance, at least two | 32 | 11.09 to 11.20 | 2.44 to 2.34 | 2.05 to 2.26 |
| Of those, prior carry shares within 10 points | 14 | 11.64 to 9.52 | 2.78 to 2.41 | 2.38 to 2.08 |
| Of those, prior spread above 10 points | 18 | 10.67 to 12.51 | 2.18 to 2.29 | 1.80 to 2.39 |

Spread is the maximum minus minimum prior projected share of designed rushes in percentage points. The 14 close cases came from seven seasons. In 13, all earlier games came from a single stretch, so repeated observations often describe the same decision. Moving the cutoff to five points left ten cases and improved carry error by 2.05 points. At 15 it left 21 and improved it by 0.39. For each season from 2021 onward, refit using only earlier seasons. With the ten-point split, moving halfway improved carry error from 10.70 to 8.43 in six close cases and worsened it from 13.72 to 15.97 in nine others.

For the 14 close cases the middle 95% of paired changes in carry error was -3.64 to -0.81 points. The actual work was harder to predict. Moving the separate opportunity estimate halfway toward the last promoted game's actual opportunities left its mean absolute miss at 5.86 opportunities either way. Only three picks combined a close prior spread with a reference share of 24% or less. Two led and played.

Among the 32, adding an indicator for prior experience and the mean actual share from earlier promotions to the original equations lowered ESPN carry error from 11.09 to 10.41 and target error from 2.44 to 2.40. The carry difference interval was -1.39 to +0.43. Fitting the weight separately by share in the other seasons also failed to improve both shares. In an inner season holdout on known replacements with two or more prior games, all nine training sets selected 50% for carries and 25% for targets from quarter steps. On the 32 picks that gave 11.20 and 2.30 points of error.

The other RBs projected for at least two opportunities, excluding the pair, were identical in the last promotion and the reference game in only seven cases. Halfway improved carry error from 6.02 to 3.63 there but worsened it from 12.51 to 13.32 in the other 25. This comparison can register a third back dropping out simply because the starter returned. It cannot isolate a change in personnel.

### The apparent advantage behind a dominant starter

**Derived.** Require two or more prior games and a starter projected for at least 70% of RB opportunities in the reference game. In seven of eight known replacements the baseline underestimated ESPN's carry share. The mean signed shortfall was 9.51 points. Dropping the last game's usage still left 8.26. Without any prior promotions the 68 known replacements behind such starters were overestimated by 1.96 points on average.

Picking in advance changes the result. Only seven of ten candidates played and led. Frank Gore in 2019 week 17 and Deon Jackson in 2022 week 16 played behind another projected leader. Jordan Mason in 2024 week 14 did not appear. The mean error changed direction to an overestimate of 5.99 points. Halfway increased the absolute carry miss from 18.15 to 18.33, against an improvement from 9.82 to 6.85 when the beneficiary was known. Automatically crediting the previous number two with the lead role would miss precisely these cases.

**Limits.** Intervals resample whole seasons 10,000 times with replacement, keeping paired held-out errors fixed and weighting by events. The groups and cutoffs were explored on this sample. A replay of the 2026 [projection log](espn-projection-model.md) in weeks 6 to 12 found only one repeat among the four advance picks still ranked first and second immediately before the first recorded withdrawal later than 36 hours after the reference kickoff and before the target kickoff. In week 9 Tyler Allgeier's ESPN projection ended at 13.22. Using the pre-withdrawal lines and the refit gave 11.30. Moving halfway gave 10.67. The other three had no earlier comparison.

**Untested.** In a separate period, freeze the candidate before the ruling, score misses even when another player leads, and compare the baseline share equations with moving halfway only when two or more previous shares span at most ten points. Check the candidate's availability and the competing backs at that instant. Report candidate selection, projected shares, and actual work separately. The current sample cannot settle a live weight or the effect of a change of coach or personnel.
