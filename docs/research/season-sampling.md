# How many NFL draws does a lineup decision need?

**Research date** December 23, 2026

**Status** Dated sampling experiment for #905. The other leads there remain open. No change to the solver, odds, or installed model.

**Derived.** In a synthetic 12-team league, 4,096 independent outcomes per NFL game were enough to make most week 14 receiver decisions cheaply if the simulator averaged over playoff paths. Compared with one playoff bracket per season, shuffling games four ways and averaging the brackets cut the standard deviation of a title-odds difference from 0.289 to 0.068 percentage points. The average shortfall from an independently selected reference lineup fell from 0.0725 to 0.0021 percentage points of title probability, counting all decisions. The latter is smaller than the noise in the displayed odds. The fixed projections and independent weeks make this a favorable case for reuse.

## Design

[Reproduction commands](../../experiments/README.md#reuse-study) use the [recorded ESPN and nflverse inputs](nfl-game-errors.md#1-reads-and-sample) and the experimental joint model at `17cff251`. Fit on 2018 through 2021. Generate 131,072 independent draws of each of 62 NFL games in 2025 weeks 14 through 17, seed 905. Keep the partial PPR score for every listed player in units of 0.02 points, checking the conversion against the league scorer. Hold each game's input projections fixed. Everyone plays. The absence of injuries, changing projections, and future manager choices is important here.

Use the [season benchmark](../../experiments/README.md#run-the-comparison). Twelve synthetic teams start even with one regular season matchup left. Fantasy rosters are dealt anew each week by projected points. Six teams qualify and two get byes. The higher seed wins a playoff tie. Only the current week's lineup changes. The new calculation of seeds and brackets matched the season engine in 20,480 comparisons on the first batch. An exhaustive three-draw test checks the averaging step against all 27 playoff paths, including ties.

For each team compare its third starting receiver against the seven highest projected unclaimed receivers, changing only that team. Also compare just the first alternative, force a pick from the seven replacements, and for team 12 try all 32 combinations of replacing the last starting receiver, running back, tight end, kicker, and defense with the first free agent at each position. These are fixed lineup hypotheticals. A waiver claim could fail or alter another team's choices. The experiment does not simulate that.

## Reusing draws

**Derived.** Work in blocks of 256 independent seasons. A game shuffle permutes the 256 indices separately for each NFL game, keeping all its players together. The same permutation applies to every candidate. A week shuffle keeps all the games of a scoring week together. Four passes means the original pairing plus three shuffles. Simply replaying the identical NFL paths with the same fantasy inputs and tiebreakers returns exactly the same results.

**Playoff averaging.** Once the regular season sets the seeds, take every combination of the three playoff weeks in the block. There are 256 cubed possible paths per seed order. Avoid enumerating them by measuring the joint frequency of both opening-round winners, then both semifinal winners for each possible pairing, then the final win probability given the two finalists and their seeding. For two simultaneous matchups A and B the four probabilities follow from the frequency of A winning, B winning, and both winning. Multiplying the marginal probabilities would lose dependence when players in different matchups share a game. Between weeks the fixed model draws independently, so the weighted sum is exact for these empirical weekly distributions. It still has sampling error from the original 256 draws.

### Precision

**Derived.** Pool 16 blocks at a time to compare 32 independent estimates at 4,096 draws per game. Each SD below is the square root of the mean variance, over 12 unchanged team probabilities or 84 paired differences between a replacement and the original lineup. Units are percentage points. The final column pairs adjacent independent estimates and counts how often they pick the same receiver from eight, averaged over teams.

| Method | Title SD | Title difference SD | Repeat agreement |
| --- | ---: | ---: | ---: |
| One season per row | 0.411 | 0.289 | 39.1% |
| Four week pairings | 0.281 | 0.172 | 57.3% |
| Four game pairings | 0.265 | 0.157 | 60.4% |
| Sixteen game pairings | 0.193 | 0.088 | 75.5% |
| Playoff averaging alone | 0.199 | 0.107 | 77.6% |
| Four game pairings with playoff averaging | 0.184 | 0.068 | 84.9% |

Do not count the 16 pairings as independent. Over the 512 original blocks, doing so would predict 0.417 points of uncertainty in the headline title chance against 0.788 measured, and 0.303 in the paired differences against 0.359 measured. Use the spread across independent block estimates divided by the square root of the block count. Shuffles within a block share their data.

**Inferred.** For the strongest team (about 28% title probability), two independent estimates within 0.5 percentage points of each other 95% of the time would take about 61,000 independent draws apiece with direct simulation or 17,400 with four game pairings and playoff averaging. This extrapolates the measured single-block SDs of 2.778 and 1.488 points using `256 * 2 * (1.96 * SD / 0.5)^2`. At a tolerance of 0.1 points multiply by 25. At 1 point divide by four. These normal approximations depend on the team and season state.

## Choosing a move

**Derived.** Use the first 65,536 independent rows for repeated searches. Select a reference leader using the next 32,768, then evaluate each choice against that leader on the final 32,768. Both reference stages use four game pairings and playoff averaging. The reference is fallible. A negative shortfall is possible. Ties favor the first candidate, normally the current lineup. The unit of replication is a block of football outcomes across all teams and candidates. The menus share players and are not independent leagues.

| Independent draws per game | Direct agreement with reference | Averaging with four pairings | Direct mean shortfall | Averaging mean shortfall |
| ---: | ---: | ---: | ---: | ---: |
| 256 | 27.1% | 61.8% | 0.2250 | 0.0688 |
| 1,024 | 35.5% | 81.0% | 0.1745 | 0.0143 |
| 4,096 | 58.3% | 89.6% | 0.0725 | 0.0021 |
| 16,384 | 79.2% | 93.8% | 0.0145 | 0.0005 |

At 4,096 draws the two methods picked a lineup trailing the reference by more than 0.1 points on the final sample in 45 and 1 of 192 decisions respectively. The standard errors of the two average shortfalls across 16 searches were 0.0081 and 0.0010 points. Holding the search choices fixed, the separate errors across audit blocks were 0.0018 and 0.0005. These exclude uncertainty in the identity of the reference leader. At 16,384 there are only four searches.

The current starter was the reference choice on 11 teams. Keeping every starter would give up only 0.0057 points on average. On team 9 the reference switched from Alec Pierce to Luther Burden III and the final estimate favored the switch by 0.069 points. On team 12 the same pickup in place of Jordan Addison was within 0.004 points of unchanged. These are conditional model values for these synthetic rosters.

**Close calls.** At 4,096 draws with playoff averaging and four pairings, agreement was 95.8% for two choices. With seven replacements and no option to keep the starter, agreement fell to 48.4%, but the mean shortfall was 0.0038 points with an audit error of 0.0051. In the single 32-option example, only 6 of 16 searches chose the reference leader. Their mean shortfall was -0.0005 points with an audit error of 0.0034. Insisting on the same winner every time would spend many draws resolving differences this sample cannot establish.

**Screening.** In the eight-way search, retaining just the top two at 1,024 draws excluded the reference leader 11.5% of the time even with the combined method. Ranking the survivors on 3,072 fresh draws gave a 0.0073-point shortfall, almost the same as retaining all 4,096 for those two (0.0074). Eliminating candidates more than two paired standard errors behind at 1,024 and 2,048, then picking at 4,096, kept 2.22 finalists on average. It dropped the reference leader 2.6% of the time and gave up 0.0022 points. These estimates use just four and eight blocks at the early looks. Repeated selection means this rule carries no confidence guarantee.

Another simple check kept the starter unless the best alternative led by more than twice its paired error. At 1,024 and 4,096 draws the resulting shortfalls were 0.0034 and 0.0009 points. This fixture favors waiting because the projected starter usually wins. In the forced seven-way choice at 4,096, similarly favoring the top projection gave up 0.0073 points compared with 0.0038 when taking the estimated leader. More genuine close decisions are needed to choose a fallback.

## Weekly and live odds

**Derived.** For the same pregame lineups at 4,096 draws, 16 game pairings lowered the SD of a weekly win chance from 0.767 to 0.630 points, and that of a paired weekly difference from 0.474 to 0.226. The playoff shortcut has no role here.

Use a separate retrospective check on recorded games from 2022 through 2025. Pair consecutive qualifying NFL games within a week at the same [clock checkpoints](nfl-game-draw.md#what-the-state-adds), excluding any leftover single game. Compare the home quarterback and top projected receiver against the visiting pair, reversing the sign in the second game. Use the highest projected passing attempts and WR targets for selection. Keep recorded production and draw the rest of regulation. The synthetic margin aligns games by remaining time. Actual kickoff times can differ. Draw 512 times per game. Compare matching row indices with averaging every pair, counting ties as half. Sort one game's margins and count how many fall below or equal to each margin from the other game.

| Checkpoint | Pairs | 64-draw SD in points, aligned / all pairs | 512-draw Brier loss, aligned / all pairs |
| --- | ---: | ---: | ---: |
| Start of second half | 475 | 5.01 / 3.98 | 0.16619 / 0.16541 |
| Five minutes left | 475 | 3.41 / 2.70 | 0.07421 / 0.07410 |

SD uses eight independent groups of 64 draws per game and averages variances over matchups. Brier loss compares each full 512-draw forecast with the recorded result, splitting ties. Combining 512 draws per game took about 60 microseconds per forecast after drawing the games. With 64 draws per game, using all pairs cut sampling variance about 37% at both checkpoints. The small changes in loss against actual results do not establish a change in football forecast quality. The same games appear at different checkpoints. Earlier work explored this history, and historical projections may have been revised.

## Cost and limits

**Derived.** On development hardware a single worker took 71.04 seconds after preparation to generate, score, check, and save one batch of 4,096 seasons. Eight workers produced all 32 batches in 396 seconds including the initial fit in each worker. Repeating the first batch with one worker gave identical player IDs, game order, and scores.

For all 128 candidate columns together, median seconds on the first three batches with one replay worker were 0.180 for a direct pass, 0.262 for a pass that also averages playoffs, and 0.815 for three more game shuffles with playoff averaging. The combined replay therefore costs about 1.1 seconds after generation. Timings include sorting seeds and resolving ties. They exclude reading the saved arrays, constructing the fixed rosters, and preparing the tie coins. This vectorized experiment exploits one regular game per team, a fixed playoff bracket, and fixed lineups. End-to-end latency on a deployment host remains unmeasured.

**Inferred.** Try 1,024 independent draws for a first comparison, extend promising close calls to 4,096, and check paired errors across independent blocks before reporting a clear winner. If the goal is a stable absolute probability, use a separate budget. Reusing a prepared sample across candidates still leaves a risk of choosing a move that happens to fit that sample.

**Limits.** All reorderings here require independent inputs across the units shuffled. For example, suppose a player has a 50% chance to play both weeks and otherwise misses both. A team that needs him in both weeks has a 50% chance of that happening. Shuffling weeks independently gives 25%. Keep the two weeks together or draw the second conditionally. The same constraint applies to shared weather, moving projections, and persistent roles. A simulated manager can use only the information visible at the decision time, even if the whole season has already been sampled.

**Untested.** This study cannot size the bias from breaking those links in a moving-projection model, or the benefit of repeated manager decisions on one football future. The fixed benchmark has neither. Staggered locks, linked absences, waiver responses, cheaper football models, live drift, and deployment throughput need separate measurements. The synthetic choices measure sampling quality under the model. No conclusion about real championship gains follows from the experiment.
