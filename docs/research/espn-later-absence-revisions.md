# Who picked up the missing work in weeks 13 to 15?

**Research date:** December 21, 2026.

**Status:** Dated evidence for #848. This tests changes in ESPN projections and authorizes no feature.

**Derived.** When the second back sat, the lead back's median change was +0.01 PPR points. Giving him part of the missing work increased the mean error. When the lead back sat, the next back gained in all ten cases, by a median 5.48 points. Only two of those ten were fresh absences with the same pair seen before. Neither supports increasing the weight on an earlier promotion on the strength of this test.

## What the recorder saw

**Observed.** The [projection recorder](espn-projection-model.md) kept weekly changes during the 2026 season. The [public player pool and schedule](espn-projection-accuracy.md#1-the-reads) supplied the results, stored projections, and kickoff times.

```http
GET /apis/v3/games/ffl/seasons/2026?view=proTeamSchedules_wl
Host: lm-api-reads.fantasy.espn.com

GET /apis/v3/games/ffl/seasons/2026/segments/0/leaguedefaults/3?view=kona_player_info
Host: lm-api-reads.fantasy.espn.com
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}
```

David Montgomery (4035538) had this weekly result.

```json
{"appliedTotal":0.0,"externalId":"401873113","id":"01401873113","proTeamId":34,"scoringPeriodId":14,"seasonId":2026,"statSourceId":0,"statSplitTypeId":1,"stats":{}}
```

In the December 9 log, Woody Marks (4429059) already had `"23":14.28594595` carries and `"58":2.289956666` targets and Jawhar Jordan (4429939) had `"23":6.666774776` and `"58":1.635683333` about five minutes before the recorder first showed Montgomery's line gone.

## Replay

**Derived.** Fit on the 244 single-poll revisions in weeks 5 to 12 from #845. Test on target weeks 13 to 15 beginning December 1 Eastern, after the week 12 games. Exclude eight earlier week 13 revisions and the unplayed Kansas City and New England game. The later revisions were unused in choosing the points rule. The volume comparison and the checks on timing below are exploratory.

Replay changes in order for QBs, RBs, WRs, and TEs. Keep the latest line per player and week, removing an old club's line on a move before counting withdrawals. Group polls with weekly projection changes for weeks 5 to 15 within 15 minutes of the first such poll, starting again at the next change outside the window. Compare each club and target week just before and after the group. The grouping addresses updates like Houston's. It can combine unrelated edits. No included group crossed kickoff.

Keep losses of positive lines within seven days before kickoff with a positive QB on both sides. Require an empty result on that club for each missing player to confirm the absence retrospectively. The prediction assumes the absent names are supplied. Rank by positive PPR points at each position before the group. Count multiple losses together. Use no later lines to name beneficiaries. There were 80 revisions in 60 club-weeks across 28 clubs, with 27, 25, and 28 revisions by week. A player can appear in more than one revision.

Compare three predictions for every previously projected survivor.

- **Unchanged** keeps his earlier line.
- **Points** adds a fraction of the withdrawn PPR points. Take the training median of individual change divided by the amount withdrawn, by absent position and rank (one shared group for multiple losses), survivor position, and survivor rank after excluding those absent (first, second, or deeper). Use zero for missing groups.
- **Volume** fits the same fractions separately for carries and targets where the corresponding withdrawal was positive. Scale each survivor's yards, TDs, two-point conversions, and lost fumbles for that kind of work, plus catches for targets, in proportion to the new volume. Floor volume at zero and leave an existing zero at zero. Keep other scoring components fixed. Score in PPR and again without reception points, keeping the players and ranks fixed. These partial lines do not cover bonuses or custom rules.

For example, when the RB2 sits, the RB1 fractions were 13.19% of points, 8.99% of carries, and 9.87% of targets. Neither allocation balances club totals. Measure against the first grouped revision, before any further changes. Report mean absolute errors. Weekly differences keep all rows for one week together. Three weeks give little information about uncertainty beyond those weeks.

## Where the work went

**Derived.** Each triple gives mean carries, targets, and rushing plus receiving TDs per revision. TDs stand in for scoring opportunities. Counting passing TDs again would double count scores. Seven survivor lines started with small negative TD totals, retained as published. The club change includes everyone, including new lines. The signs on the last column are after minus before.

| Removed | Revisions | Withdrawn | Newly projected players | Club change |
|---|---:|---:|---:|---:|
| RB2 | 11 | 5.38 / 1.30 / .201 | 3.27 / .81 / .122 | .00 / .00 / -.001 |
| RB1 | 10 | 15.83 / 3.05 / .709 | 4.46 / .96 / .144 | -.66 / +.07 / -.019 |
| WR1 | 2 | .07 / 7.83 / .461 | .00 / .47 / .023 | -.57 / +.15 / -.174 |
| WR2 | 8 | .46 / 5.06 / .269 | .00 / .81 / .049 | .00 / .00 / .000 |
| TE1 | 8 | .03 / 4.24 / .165 | .00 / 1.17 / .054 | +.10 / -.03 / +.071 |
| QB1 | 4 | 3.31 / .00 / .130 | 3.22 / .15 / .081 | -.06 / -.13 / -.220 |
| Multiple | 2 | .00 / 2.25 / .136 | .00 / .88 / .046 | -.76 / +.47 / +.314 |
| All, including deeper losses | 80 | 2.98 / 2.30 / .209 | 1.17 / .70 / .063 | -.06 / -.05 / -.002 |

Club totals moved by an average of .23 carries, .19 targets, and .040 TDs in absolute terms. For RB2 losses they barely moved. The previously projected lead back gained a mean .15 carries and lost .01 targets. Other previously projected backs gained 1.96 carries and .31 targets. New backs appeared in six of eleven revisions. In Tampa Bay in week 13, Sean Tucker went from 0.03 to 7.77 points while Bucky Irving fell from 23.02 to 22.27. In Jacksonville in week 14, Bhayshul Tuten reappeared at 12.32 while Ameer Abdullah fell from 7.16 to 2.44. The leader played in all eleven revisions, which cover ten club-weeks with Detroit twice in week 15. Excluding Jacksonville still left unchanged ahead of both allocations for those ten leaders (.694 versus .832 and .796).

**Derived.** For the highest remaining player at each position, counts are gains / losses exceeding .05 PPR points in magnitude. The rest stayed within .05. All four QB replacements started without positive lines.

| Removed | Revisions | QB | RB | WR | TE |
|---|---:|---:|---:|---:|---:|
| RB2 | 11 | 2 / 1 | 5 / 3 | 1 / 2 | 0 / 1 |
| RB1 | 10 | 6 / 1 | 10 / 0 | 5 / 2 | 4 / 1 |
| WR1 | 2 | 0 / 2 | 0 / 2 | 2 / 0 | 2 / 0 |
| WR2 | 8 | 1 / 0 | 5 / 0 | 4 / 3 | 5 / 2 |
| TE1 | 8 | 2 / 0 | 2 / 0 | 4 / 2 | 8 / 0 |
| QB1 | 4 | No survivor | 0 / 3 | 1 / 3 | 1 / 3 |
| Multiple | 2 | 1 / 0 | 1 / 0 | 1 / 0 | 2 / 0 |

## How much could be predicted?

**Derived.** Errors across survivors. Deeper means RB3, WR3 and below, or TE2 and below. The weekly column gives volume minus unchanged in PPR, in week order. Negative favors volume.

| Removed | Rows | Unchanged | Points | Volume | Weekly differences | Without reception points, unchanged to volume |
|---|---:|---:|---:|---:|---|---:|
| RB2 | 110 | .353 | .321 | .366 | -.039 / +.223 / +.015 | .295 to .301 |
| RB1 | 107 | 1.067 | .569 | .603 | -.311 / -.530 / -.473 | .907 to .508 |
| WR1 | 23 | 1.417 | .927 | 1.051 | absent / -.365 / absent | 1.014 to .755 |
| WR2 | 82 | .836 | .437 | .477 | -.391 / -.309 / absent | .562 to .340 |
| TE1 | 84 | .606 | .371 | .366 | -.357 / -.282 / -.197 | .399 to .257 |
| QB1 | 42 | .251 | .200 | .251 | .000 / .000 / .000 | .220 to .220 |
| Multiple | 19 | .841 | .848 | .920 | +.173 / absent / -.005 | .621 to .665 |
| All, including deeper losses | 842 | .494 | .349 | .369 | -.114 / -.180 / -.084 | .371 to .278 |

For the 842 survivors the volume rule reduced carry error from .220 to .159, target error from .191 to .145, and TD error from .021 to .016. In 43 revisions the methods missed 55 newly positive lines (4 QB, 15 RB, 21 WR, and 15 TE), including 39 worth at least one point. They accounted for 186.53 of 553.72 gross PPR points gained. Including those lines with predictions of zero raises the three PPR errors to .672, .536, and .554.

A positive projection can still hide a new role. Twelve survivors started with no carries or targets and picked up 22.92 carries and 13.27 targets, gaining 38.30 PPR points. The volume method missed all that work. Tucker and Seth McGowan alone picked up 9.68 carries and 2.44 targets in two RB2 withdrawals.

### The named replacement

**Derived.** Choose the highest remaining pre-change projection at the position. For a departing leader, also run the [shipped promotion equations](espn-projection-model.md#10-the-backup-promotion-rebuilt-on-the-model) on the preceding game's stored projections and result, with the upcoming lines and opposing defense as recorded before the group. Apply the ordinary projection floor in each scoring system. When the departing player had no prior projection, carry forward the previous leader only if he is the candidate. Keep any miss when someone else leads. The RB2-out row concerns an existing starter, outside the promotion equations.

| Removed | Cases | Unchanged | Points | Volume | Existing | Without reception points, unchanged / volume / existing |
|---|---:|---:|---:|---:|---:|---:|
| RB2 | 11 | 1.060 | 1.263 | 1.201 | N/A | .972 / 1.085 / N/A |
| RB1, first recorded pairing in this role | 5 | 8.117 | 1.370 | 1.743 | 1.680 | 6.984 / 1.178 / 1.567 |
| RB1, repeat after return | 2 | 2.481 | 1.795 | 1.497 | 1.446 | 2.209 / 1.155 / 1.338 |
| RB1, continuing | 3 | 4.115 | 1.334 | 1.561 | 2.684 | 3.378 / 1.727 / 2.497 |
| RB1, all | 10 | 5.789 | 1.444 | 1.639 | 1.934 | 4.947 / 1.338 / 1.800 |
| WR1, continuing | 2 | 2.963 | 1.046 | 1.313 | .754 | 2.058 / 1.035 / .391 |
| TE1, fresh | 4 | 1.921 | .803 | .785 | 1.170 | 1.172 / .475 / .697 |
| TE1, continuing | 3 | 2.049 | 1.069 | 1.138 | .460 | 1.154 / .654 / .238 |
| TE1, comparable | 7 | 1.976 | .917 | .936 | .865 | 1.164 / .552 / .500 |

In Philadelphia in week 14 the prior TE leader differed from the candidate, leaving seven comparable cases. The candidate led in five. Both WR cases and three TE cases were continuations. There were no fresh WR or TE repeats. The QB fallback depends on status and ownership outside this replay. The RB1-out candidate led nine times. In Miami in week 15, Kaytron Allen went from .86 to 9.27, overtaking Jaylen Wright at 8.11. For RB1 losses the existing estimate beat unchanged by 4.00, 4.87, and 2.07 points by week. For RB2 losses volume worsened the leader's error by .217 and .534 in the first two weeks and improved it by .013 in the third. Week 14 had only Jacksonville.

### How much did the backup's recent game matter?

**Derived, exploratory.** For the seven fresh RB1 absences refit the target and designed carry shares by least absolute deviations on 239 known replacements in 2018 through 2025 from #850. Use the same pre-change inputs and floor. Share errors are in percentage points. Each row starts with the preceding game's projected starter share. The backup's actual share uses non-passer carries or team targets. The final two rows separately add team concentration (the mean share of RB carries plus targets taken by the busiest back in earlier games) or prior experience (an indicator and the mean actual share in earlier promotions, zero without history) to the full three inputs.

| Inputs beyond starter | Carry error | Target error | PPR error at revision | PPR error vs final projection |
|---|---:|---:|---:|---:|
| None | 7.86 | 2.33 | 1.12 | 1.11 |
| Backup projected share | 7.00 | 1.52 | 1.71 | 2.01 |
| Also backup actual share | 6.80 | 1.49 | 1.62 | 1.99 |
| Also team concentration | 7.00 | 1.41 | 1.77 | 2.13 |
| Instead add prior experience to the three inputs | 9.01 | 1.44 | 1.91 | 1.82 |

The starter alone gave a closer point total despite worse shares. Adding the last game to both projected shares helped a little in aggregate and hurt on the only week 15 case, Tucker (1.86 to 2.57). Five cases came from week 14. Adding prior experience worsened the immediate PPR miss from 1.62 to 1.91 but improved the miss against the final line from 1.99 to 1.82. Only two had that experience.

For a repeat, require that the candidate previously played and led the position in projections for that club this season while the same starter had an empty result and no positive line, then the starter returned and played. Move both shares from the existing equations halfway toward the latest such ESPN shares.

- In week 13 Devin Singletary had one prior game. The estimate moved from 10.25 to 11.67. ESPN went from 6.08 to 9.16 and eventually 12.82. Tyrone Tracy Jr. appeared at 8.26 in the revision. Singletary had eight carries and two targets in the game.
- In week 14 Marks had four prior projected carry shares of 60%, 60%, 68%, and 67%. The estimate moved from 12.03 to 12.25. ESPN went from 8.35 to 10.23 and eventually 10.14. The carry estimate moved from 61.83% to 64.41% against 60%. Two other backs appeared. Marks had 13 carries and five targets.

Only Marks met the exploratory rule of at least two earlier shares spanning at most ten points. Both games' final lines had already entered the earlier exploration. Week 15 supplied no fresh repeat, so the cutoff still has no independent test.

**Sensitivity.** Single polls gave 83 revisions. The RB2-out leader still did worse with volume (1.216 versus 1.088). Two RB1 replacements had already gained before the withdrawal poll. Grouping at ten or thirty minutes gave the same 80 revisions and the same survivor errors as fifteen. Ten minutes missed Tracy's arrival, changing the apparent club totals and Singletary's share.

**Inferred.** A direct replacement estimate for a lead back remains defensible. The next TE gained in all eight revisions. Volume did better than the existing estimate in four fresh cases and worse in three continuations, too few to choose a new rule. The WR2 losses show gains in accuracy across the offense but hardly any for the leading receiver (.272 unchanged and .272 with volume). The results give no reliable automatic increase for a starter losing his backup. For deeper losses, incoming players, QB changes, and overlapping absences, the evidence does not establish an allocation of the missing work. A change in projections can include a returning teammate or unrelated news.

**Untested.** Prior box scores here are the stored results, which can contain later corrections. The recorder does not establish when news became available, who was healthy at a hypothetical decision time, or what ESPN would have changed with only that news. More fresh repeats with the candidates and competing backs identified beforehand are needed to test the history rule. Actual fantasy scoring and the season simulation are outside this comparison.

## December 22, 2026. Which other receivers gained?

**Derived, exploratory.** Break the volume comparison above down by individual role, using the same 244 earlier revisions for the fractions and the same 80 later groups for errors. Compare receivers with positive targets before the withdrawal, ranked by PPR within the position before anyone is removed. Leave rushing unchanged for these rows. Each fraction is per player. The fourth and deeper WRs share one fitted fraction. The role breakdown was inspected to choose which estimates to use, so these are later observations for the fitted rates and no independent confirmation of the choice of roles.

| Out | Player | Fraction of withdrawn targets | Rows | Target error, unchanged to rebuilt | PPR error, unchanged to rebuilt | Without reception points |
|---|---|---:|---:|---:|---:|---:|
| WR2 | WR3 | .2386 | 8 | 1.555 to .541 | 2.747 to 1.056 | 1.795 to .755 |
| WR2 | WR4 and deeper | .2000 | 12 | 1.461 to .680 | 2.523 to 1.198 | 1.578 to .752 |
| TE1 | TE3 | .3077 | 6 | 1.896 to .658 | 3.160 to 1.151 | 1.843 to .680 |

PPR error improved in both represented weeks for each WR group and in all three weeks for TE3. The eight WR2 withdrawals included Cincinnati twice in week 13. The six TE3 observations included two teams twice each. The two WR1 withdrawals came in the same week. A second remaining RB after an RB1 withdrawal had both carries and targets to scale in just two of the later cases. Increases at a player's existing rates cannot account for a first target or carry.
