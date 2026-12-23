# Drawing remaining NFL stats from similar games

**Research date** December 21, 2026. Second-half checkpoint corrected and replayed December 22, 2026.

**Status** Dated experiment for #841. No change to season odds. The production draw, its comparison with a correlated player model, and live integration remain open in #593 and #606.

**Derived.** With five minutes left, matching both teams and the current possession reduced the root mean squared error for the offense's remaining pass attempts from 3.97 to 2.96 compared with scaling the pregame projection by time left. At kickoff the pregame projection beat the historical match. A whole historical continuation kept player credits together but could start with an impossible play on the actual field.

## Method

[Reproduction and standalone draws](../../tools/espn-projection-model/README.md#replaypy) use the [same ESPN and nflverse reads](nfl-game-errors.md#1-reads-and-sample). The library has 776 regular-season games from 2018 through 2021. Evaluate on 982 of the 1,087 games present in 2022 through 2025. No evaluation game enters the library. These are retrospective comparisons. The projections can be revised, club assignment can use a later appearance, and the state features were explored on this history. This is no substitute for a prospective check.

Use the same exclusions and club placement as in the [game error study](nfl-game-errors.md#3-the-two-sides-of-the-box-score). Before fitting or evaluating, place a receiver without a club only if his catches, yards, and TDs match one club's remaining passing line within 0.0001 apiece and no other candidate matches that club. This restored one line in 2022. Require positive team attempts, carries, targets, field goal attempts, and defensive sacks, and passing totals within 0.01 of receiving totals in each of those three stats. Skip games failing on either side. For negative receiving TDs, set the negative weights to zero and rescale the positive weights to the projected passing TD total. This convention preserves their ratios. It cannot recover the omitted rate. The draw applies the same repair to incoming lines and leaves the source untouched.

At kickoff match the two clubs' projected attempts, carries, passing and rushing yards, and total offensive TDs, home first. Live, put the offense first and use the same minute of regulation, weighting those pregame features by the fraction of regulation left. Match seconds, margin, whether trailing by at least four in the final two minutes, yards to goal, down, distance, and both timeout counts. Use squared distance with the scales in `game_draw.py`. Take the closest state per game and weight the nearest 32 games equally. The weights, scales, and neighborhood size are exploratory.

One sample takes both sides' remaining regulation plays from that point. Each completed pass credits one passer and one receiver with the same yards and TD flag. An interception, sack, or covered lost fumble credits the opposing defense. Count new drives and allocate passes, targets, carries, field goal attempts by distance, and extra points from the requested rosters. Use separate projected weights for TDs, other catches or carries, and incomplete targets, falling back to the role's total opportunities for an empty category. Fantasy points never enter selection, allocation, or evaluation.

## What the state adds

**Derived.** At each checkpoint take the first down-bearing row with complete fields in the window (1,741 to 1,800 seconds or 241 to 300 seconds). At halftime, an untimed second-quarter play can have 1,800 seconds remaining, just like the opening snap of the third quarter. Keep its credits in earlier forecasts but exclude it from the second-half window in both the library and the evaluation games. At kickoff the first team is home, then it is the team in possession. The first two columns compare the means for that team's pass attempts, using the pregame projection times the fraction of regulation remaining and the mean of the matches. The other columns compare distributions using the continuous ranked probability score (CRPS). The clock distribution uses one first observation per library game in the same window, with the same ordering of the sides. At kickoff it uses every library game. Lower is better throughout.

| Checkpoint, 982 games each | Scaled RMSE | Match RMSE | First team CRPS, clock / match | Both teams' sum CRPS, clock / match | Difference CRPS, clock / match |
|---|---:|---:|---:|---:|---:|
| Kickoff | 7.557 | 7.804 | 4.663 / 4.427 | 6.241 / 5.718 | 6.716 / 6.671 |
| Second half | 6.177 | 5.671 | 3.609 / 3.193 | 4.208 / 4.109 | 5.768 / 4.848 |
| Five minutes | 3.971 | 2.965 | 2.030 / 1.492 | 2.505 / 2.360 | 3.485 / 2.489 |

**Derived.** A separate check takes the first qualifying down with 10 to 20 seconds left, at or inside the opponent's 20. Count any subsequent passing or rushing TD for the team in possession, including the selected down. The clock comparison uses all library games with a down in those seconds. CRPS here is the Brier score for a binary outcome.

| Deficit | Games | Actual TD games | Sum of match probabilities | Brier, clock | Brier, match |
|---|---:|---:|---:|---:|---:|
| 4 to 8 | 22 | 13 | 9.03 | 0.505 | 0.252 |
| 1 to 3 | 19 | 3 | 0.97 | 0.139 | 0.141 |

The match still underpredicted in both small groups. The TD score was also slightly worse at the start of the second half (0.191 versus 0.188). The comparisons are descriptive. Neither 22 games nor repeated draws from 32 continuations establish calibration.

## Workload and cost

**Derived.** Fit one concentration per opportunity from the [allocation errors](nfl-game-errors.md#4-sharing-a-total-and-preserving-each-mean) on eligible fitting clubs. Match the sum of excess squared error to the sum of binomial variance times (club volume minus one) divided by (concentration plus one). This gave 13.67 for carries and 58.82 for targets. Multiply each player's role weights by one gamma draw of mean one and shape equal to concentration times projected share, then normalize within event. A player with zero share gets zero weight. Conditioning on event type means this is an approximation to the allocation used to fit those concentrations.

For each side's projected leader in each stat with a recorded line, excluding overtime games, score 32 kickoff draws against ESPN results. On 1,846 lines per stat, CRPS for carries was 3.184 with fixed weights and 3.187 with varying weights. Targets gave 1.874 and 1.878. The extra variation seen in the aggregate did not translate into a clear gain for the leaders. Missing results, availability, and sampling error limit this comparison.

**Observed.** On Python 3.14, one run of 10,000 varying-share draws of 2024 week 15 Washington at New Orleans took 4.96 seconds from kickoff and 2.72 seconds from 17 seconds remaining, after loading the library. Preparing the two queries took about 2 and 5 milliseconds respectively. This is a scalar loop reusing each query. Different states require their own searches. This does not measure a vectorized season run.

**Observed.** At 17 seconds, New Orleans trailed by seven on fourth and three at the eight with no timeouts. The first draw credited an 11-yard TD on its only pass attempt. Matching a similar possession does not enforce the exact starting field position or clock. A test of the current drive under those constraints would address a failure that credit balancing alone cannot fix.

**Untested.** The sample carries no accumulated player usage or live availability. It omits overtime, conversion attempts for two, returns, points and yards allowed, and other defensive and bonus stats. It simplifies laterals, multiple fumbles, and plays involving penalties. The play-derived lines have not been reconciled to every official result. The comparison does not establish consistency between successive forecasts or the fidelity of all player distributions and correlations.

## Replaying individual players

**Observed December 22, 2026.** In the [nflverse play files and player lookup](../../tools/espn-projection-model/README.md#evaluatepy-and-comparepy), play 381 of `2024_01_ARI_BUF` had Arizona in possession. Both `posteam_score` and `defteam_score` were zero. The same row's `total_away_score` already included Arizona's six points. Use the possession and defense scores for a pre-snap replay and restore home and away order.

**Derived.** Joining the passer, receiver, rusher, and kicker IDs to `gsis_id` for the ESPN ID left two of 347,977 player credits unassigned across the 1,758 eligible regulation games from 2018 through 2025. Those credits still count for the team.

## Workloads in the joint model

**Derived December 22, 2026.** Using the same 776 fitting games and 982 later games, count carries and targets against the player's projected share of the team's realized opportunities. For a projected share `p` and team count `n`, the binomial variance is `b = n p (1 - p)`. Estimate concentration as the sum of `(n - 1) b` divided by the sum of squared allocation errors less the sum of `b`, then subtract one. Higher values mean less extra variation between games.

| Projected leader and opportunity | 2018 through 2021 | 2022 through 2025 |
| --- | ---: | ---: |
| QB carries | 51.7 | 64.1 |
| RB carries | 14.2 | 15.0 |
| RB targets | 70.8 | 87.3 |
| WR1 targets | 85.6 | 91.9 |
| WR2 targets | 68.4 | 90.6 |
| TE targets | 138.6 | 107.1 |

**Derived.** In the fitting games, find the first three consecutive pass attempts by a single player other than the projected leader, with at least one team attempt still to come. The starter attempted another pass in 12 of 112 such team games, taking 162 of the remaining 1,492 attempts. In the later games he returned in 8 of 189, taking 115 of 2,121. Using one attempt as the signal would have included 193 returns in 307 fitting cases.

**Derived.** On fourth-quarter carries with a lead of at least 17, the leading projected RB had 28.3% of 1,752 fitting carries against an expected 54.0% from pregame shares. With a deficit of at least 17 he had 30.4% of 900 against 56.5%. In the later games those shares were 25.6% against 54.6% and 29.3% against 57.5%. These counts include kneels. In the fitting games the top three WRs and TEs by projected targets together received 1,637 targets in those lopsided situations against 1,891 expected.

**Inferred.** The [standalone model](../../tools/espn-projection-model/README.md#jointpy) uses rounded concentrations of 55 for QB carries, 17 for other carries, and 90 for targets. It treats three attempts by a different passer as a change in 90% of draws. In a fourth-quarter blowout it rests the lead RB in 45% of draws, including 15% in which it also rests the three leading WR and TE options. These are approximations to the loss of workload. The play records alone do not establish whether a player was benched, injured, or on the field without a touch.
