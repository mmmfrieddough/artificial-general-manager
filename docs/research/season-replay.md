# How often would a cached NFL sample be ready?

**Research date** December 23, 2026

**Status** Offline research for #905, based on the experimental engine at `17cff251`. No change to installed odds, the recorder, or any solver. [Reproduction commands](../../experiments/README.md#replay-costs-with-absences-and-refreshes).

## What ran

**Derived.** Draw 120,000 independent outcomes for each of the 62 games in 2025 weeks 14 through 17, with the joint model fit on 2018 through 2021 and the [archived projection and play inputs](nfl-game-errors.md#1-reads-and-sample). Use seed 1905 and slices of 5,000. Keep joint stat lines for every projected player, including free agents, the absence masks and probabilities, and drive counts. A game can be reloaded and rescored independently. The sample is specific to this version of the model and inputs.

Use the current state adapter, legal lineup optimizer, bench replacements, league scoring, standings, seeding, and playoff engine. Supply synthetic league reads with 12 teams in two divisions, 13 settled weeks with seeded random scores, one regular matchup left per team, head-to-head as the first seeding tiebreaker, six playoff teams, two byes, and reseeding. The schedule fixes the first NFL game at kickoff. Six starters are locked across the league, and seven locked bench players stay out. The remaining games start later. A simulated manager knows who plays when choosing the remaining starters. Later decisions at individual kickoffs remain unmodeled.

Deal 15 players per roster by week 14 projection in a snake by position, including six bench places. Start one QB, two RBs, two WRs, one TE, a FLEX, a kicker, and a defense. Keep rosters across weeks. Restrict fantasy candidates to players with lines in all four weeks so everyone has an NFL draw. This uses hindsight for coverage. The [partial PPR rules](../../experiments/README.md#refresh-a-game) and archived lines also limit what these odds mean. Future weeks use their archived pregame projections, held fixed across runs. No forecast of a real league follows from this fixture.

**Derived.** Apply the model's healthy-player miss curves to every projected player from the club's next unstarted game. An absence affects both NFL allocation and fantasy seating. Simulated absences are independent across weeks. Current injury news can change several of those probabilities together.

## Cost of a background sample

**Derived.** Eight workers on development hardware took 434.7 seconds including preparation and compression to generate the 120,000 outcomes per game. The first 100,000 occupied 4,338 MiB of arrays and 563 MiB as 1,240 compressed NumPy files. The storage measurement includes no player score cache or production indexing. The sustained rate was about 5.8 seconds per 100,000 draws of a game across the worker pool. This is a throughput estimate for a large queue. An isolated refresh may have different latency.

## How often the inputs changed

**Observed.** The [2026 projection history](espn-projection-model.md#1-the-reads-and-definitions) extended through December 22 provides 19,992 template polls over ten complete weeks from October 11 through December 19 inclusive, Eastern time. The longest gap was 62 minutes. The recorder retained 249,835 weekly line changes through week 17 in that window, including additions and withdrawals. A player and week may appear many times.

**Derived.** Assign each change to the latest known non-null club at the poll, then to that club's game that week. Ignore games already started and byes. There were 1,863 line changes with no usable club. Use the schedule captured by December 22 as a retrospective index. Count a game just once per poll. A second workload adds changes of injury tag or club for any player carrying a projection, covering all his still projected weeks and both clubs on a move. This approximates changed inputs. A tag need not change the model's probability and a practice report or inactive list can change it without a tag.

| Trigger | Polls touching games | Game refreshes | Median games per active poll | 95th percentile | Most |
| --- | ---: | ---: | ---: | ---: | ---: |
| Weekly projection | 222 | 20,485 | 93 | 176 | 190 |
| Plus injury tags and club moves | 1,481 | 31,796 | 8 | 120 | 190 |

**Inferred.** Replay the second workload at three assumed sustained costs per game. Start current. First process every invalidated game's first 10,000 runs, then finish the 100,000. Discard any obsolete work for a game as soon as a newer change arrives. Treat the pool as a single continuous processor with instantaneous preemption and proportional costs. Count time with at least one stale game as time without a fresh league-wide sample. For comparison, also measure delay through the last game of each active poll if updates simply queue in arrival order with no cancellations.

| Seconds per 100k game | Time missing 10k | Time missing 100k | Median queue delay | 95th percentile queue delay |
| ---: | ---: | ---: | ---: | ---: |
| 6 | 0.32% | 3.05% | 54 s | 13 min |
| 30 | 1.56% | 13.88% | 5.5 min | 95 min |
| 60 | 3.05% | 24.49% | 60 min | 343 min |

**Untested.** These percentages weight all seconds equally. They say little about freshness just before a waiver or lineup deadline. The queue excludes live plays, changes as a game starts or finishes, updated model parameters, and the fantasy replays themselves. It omits feed latency, cold starts, coordination, and competition for hardware. Neither the deployment host's throughput nor the end-to-end time to answer an actual request was measured.

## What one change invalidates

**Derived.** In the first 5,000 runs, rule out team 1's first unlocked starting WR for week 14. Draw that NFL game again with the same seed and run numbers, retaining all other players' sit probabilities. Reuse the 61 other games and their scores under the same rules. Three fantasy teams' scores changed, in 4,839, 4,622, and 3,521 runs respectively. Only one roster holds the player, but the model redistributes his opportunities inside the shared game.

Apply the model's ordinary out designation across the horizon instead. The player's miss probabilities become 100%, 62%, 43%, and 34%. All four games now need replacing. The other 58 remain reusable. In weeks 15 through 17 team 1's score changed in 2,453, 1,693, and 1,229 runs. For both updates all 48 team-week scores matched fresh schedule draws over the first 128 runs. The additional three weeks moved estimated title odds by +0.16 percentage points with a 0.28 point paired standard error. This sample resolves no direction.

**Inferred.** Invalidate games by comparing actual inputs, including availability, even for unrostered players. Keep matching run numbers across candidates and a single input version per game in a comparison. With later projections reacting to simulated play, a game's inputs could depend on earlier draws. This experiment cannot establish the cost of propagating those changes.

## Replaying decisions

**Derived.** Compare keeping team 1's roster with dropping its lowest projected unlocked WR for each of seven unclaimed receivers, ranked by week 14 projection. The pickup succeeds and remains on the team all four weeks. Keep subsequent lineup choices automatic. Separately, fix week 14's nine starters, then replace the FLEX receiver with the highest projected unlocked reserve RB. In both fixed lineups a named starter who sits gets no replacement. Keep weeks 15 through 17 automatic.

For each alternative, replay every team and run through the current engine. Separately, start with the baseline team totals and champions. Recompute only team 1's weeks where its lineup candidates differ and play the standings and bracket only on runs where at least one total changes. Preserve the original run number for every seeding coin. The shortcut relies on an unchanged schedule, scoring system, tiebreakers, and opponents. Equal points alone would be insufficient if a move affected later transactions or another manager's decisions.

**Derived.** Elapsed seconds on one worker, accumulating the same 5,000-run slices. Both routes use the general engine's champion for every season. Timings omit reporting, verification, and the 1.34 seconds to construct the eight roster plans. Read, score, and baseline are shared across the seven pickups. The last two rows measure one further lineup once its own fixed baseline is available.

| Stage | 10,000 | 100,000 |
| --- | ---: | ---: |
| Load compressed NFL draws | 0.36 | 3.43 |
| Apply fantasy scoring | 0.09 | 0.92 |
| Choose the baseline lineups | 1.09 | 10.99 |
| Baseline standings and bracket | 0.37 | 3.72 |
| Seven pickups, full replay | 10.23 | 103.06 |
| Seven pickups, selective replay | 0.81 | 8.08 |
| FLEX swap, full replay | 1.45 | 14.67 |
| FLEX swap, selective replay | 0.38 | 3.83 |

The seven pickups changed a team score on 3.47% to 15.52% of runs at 100,000. The FLEX swap changed one on 99.42%. Most of the FLEX saving came from seating only the changed roster in one week. With the sample already on disk, the eight-way search including loading, scoring, preparing plans, and running the baseline took approximately 123 seconds in full or 28 seconds with selective replay, summing the measured stages. A separate check of the public two-plan comparison on already seated teams took 7.95 seconds at 100,000, including the additional outcome tallies it reports.

## Precision for decisions

**Derived.** Use the first 100,000 independent seasons for selection. For each comparison, subtract the baseline title indicator from the candidate's indicator on the same run. Estimate the standard error of the mean by dividing the sample standard deviation of those differences by the square root of the run count. These are errors in percentage points for individual comparisons, with no correction for selecting a leader.

| Move | 10k change | 10k error | 100k change | 100k error |
| --- | ---: | ---: | ---: | ---: |
| Highest projected free WR | 0.000 | 0.032 | -0.027 | 0.010 |
| Fourth highest projected free WR | +0.270 | 0.075 | +0.183 | 0.022 |
| Reserve RB for the FLEX receiver | -0.910 | 0.164 | -1.044 | 0.051 |

All ten consecutive groups of 10,000 chose the fourth receiver, as did the 100,000 combined. On the reserved 20,000 the selected receiver gained 0.210 points against keeping the roster, with an error of 0.049. This is one favorable decision. In particular, the archived later weeks already give that receiver stronger projections. The audit checks selection on fresh simulations. It cannot establish predictive accuracy against actual games. The two replay methods agreed on all 960,000 individual champions across the seven pickups and one FLEX swap.

**Inferred.** Treat 100,000 as a background sample size to try. Use the paired uncertainty for the move to decide whether to extend a comparison. At that sample size the FLEX change was clear despite an error five times as large as 0.01 points. Resolving it to that tolerance by direct sampling alone would take about 2.6 million draws at the same variance. For this workload it is also worth caching the baseline fantasy lineups and champions with the league state. Choosing the lineups costs more than loading the football sample, scoring it, or settling the bracket.

**Untested.** The broader distribution of decision difficulty, competing waiver bids, league-wide moves, staged lineup decisions, and effects of learning from simulated results remain open. No method here averages over playoff paths or treats recombinations of the same games as independent evidence.
