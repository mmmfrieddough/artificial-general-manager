# How good are the live win chances?

**Research date** December 26 and 27, 2026. [Final scores and winners](#final-scores-and-winners) was added January 1, 2027.

**Status** Dated comparison for #938. No change to the installed model, its fits, or the matchup page.

**Derived.** Once games are under way, the play-by-play model's chance of winning a fantasy matchup beats both formulas it was set against: the one in `win_chance.py` and the one ESPN's matchup page uses. Before kickoff it is level with ours and better than ESPN's, and on a real Sunday it leads ours by little. No moment tested has it worse. Its lead comes from the moments a clock cannot read: with one game left, when it and our formula were 20 points or more apart, the side the model preferred won 73.1% of the time, against 73.0% stated by the model and 43.8% by the formula.

**Derived.** Where it falls short:

- Once a quarterback is replaced, the model scores his teammates 0.9 points too high each, because the simulated plays stay as good as the starter's (#978).
- The correction it learned from ESPN's past misses gives no measurable gain in win chances, or in the four main positions together, and leaves quarterbacks too low (#982).
- It gives a club that needs a late touchdown too small a chance of one, 29.8% where 35.0% scored.
- At kickoff only about half of each disagreement with ESPN about a player shows up in the results. **Inferred:** this is the largest cause of its being no better than level there. No single step explains it.

The low figure for this season's top players is mostly this season's results. No flaw in the fit singles them out.

## Method

[Reproduction commands](../../tools/espn-projection-model/README.md#live_oddspy). The reads are those of the [game error study](nfl-game-errors.md#1-reads-and-sample) for 2018 to 2025, plus ESPN's 2026 season file and nflverse's 2026 plays, both fetched December 26, 2026, through that week's first four games. The replay takes 1,191 of 1,315 regular-season games from 2022 on, leaving out those where a club's projected lines do not add up. A game is read before a snap: score, clock, down, spot, timeouts, and every player's line so far.

**Three methods, one set of questions.** All three get the same lineups, projections, and points so far.

- *Model*: 1,024 runs a game, overtime on. Players who never appeared are absent from kickoff, as the inactive list would have them. Its Brier scores have the noise of 1,024 runs taken out.
- *Our formula*: `win_chance.py` around points so far plus the pregame projection times the share of the clock left.
- *ESPN's formula*: the same margin with the spread its matchup page uses ([the page's calculation](espn-live-game-and-news-surface.md)), with a ceiling of 1.7 times the projection. Its server's figure can differ by up to a point.

The two formulas share ESPN's way of projecting a game in progress and differ only in turning a margin into a chance.

**Each season is tested on a fit that never saw it.** 2022 is drawn from a fit on 2018 to 2021, 2023 from one on 2018 to 2022, and so on to 2026, whose fit is the installed one. The scripts that made the two shipped fits rebuild both byte for byte and gave the three between. They are not in the repository, so the commands also give the run anyone can repeat, with the shipped 2018 to 2021 fit throughout 2022 to 2025. It gives the same picture (last section).

**Scoring** is ESPN's PPR template on the stats the model draws, two-point tries and defense bands included. Finals rebuilt from the plays equal ESPN's own lines to 0.05 points for 98% to 100% of quarterbacks, backs, receivers, tight ends, and kickers, and for 88% to 92% of defenses, among those projected at 5 or more. Both sides of every comparison use the rebuilt finals.

**Situations are not averaged away.** Quiet stretches where every method agrees would hide the moments that matter, so each game counts once in each situation, at the first down that meets it. "One game left" finishes every other game and leaves one to three starters in this one, with the projected margin within 12 points. Lineups are random draws from the 16 highest projected quarterbacks, tight ends, kickers, and defenses and the 40 highest backs and receivers each week. Intervals are 95% and treat a week as one observation, since its matchups share players.

**Limits.** These are archived projections. Of 2,908 player-weeks from Weeks 3 to 12 of 2026 that could be checked against the projection last recorded before kickoff, 95% were the same and 9 differed by more than a point. In-game injury rulings are not in the replay for any method. The design of the model was informed by games from 2022 to Week 14 of 2026, the late-game parts most of all, so late-game results may flatter it. Its coefficients were not fitted on the seasons they are tested on.

## Win chances

Brier score, lower is better. The differences are the model's score less the other's.

| Moment | Matchups | Model | Less our formula | Less ESPN's |
| --- | ---: | ---: | ---: | ---: |
| All games at kickoff | 13,050 | 0.2277 | -0.0001 ± 0.0008 | -0.0060 ± 0.0017 |
| All at the start of Q2 | 13,050 | 0.1940 | -0.0041 ± 0.0014 | -0.0157 ± 0.0024 |
| All at halftime | 13,050 | 0.1484 | -0.0072 ± 0.0015 | -0.0168 ± 0.0021 |
| All at the start of Q4 | 13,050 | 0.1055 | -0.0064 ± 0.0016 | -0.0076 ± 0.0016 |
| All with 5 minutes left | 13,050 | 0.0657 | -0.0053 ± 0.0015 | -0.0081 ± 0.0018 |
| A real Sunday, 2:00 PM | 12,600 | 0.1863 | -0.0026 ± 0.0013 | -0.0131 ± 0.0019 |
| 3:15 PM | 12,600 | 0.1573 | -0.0035 ± 0.0011 | -0.0130 ± 0.0017 |
| 5:30 PM | 12,449 | 0.1121 | -0.0026 ± 0.0012 | -0.0060 ± 0.0014 |
| 9:30 PM | 11,099 | 0.0653 | -0.0010 ± 0.0010 | -0.0024 ± 0.0012 |
| Monday, 9:30 PM | 7,522 | 0.0465 | -0.0025 ± 0.0014 | -0.0035 ± 0.0018 |
| Sunday or Monday, one starter left | 12,736 | 0.0286 | -0.0025 ± 0.0008 | -0.0040 ± 0.0013 |
| Sunday or Monday, two left | 11,645 | 0.0452 | -0.0016 ± 0.0009 | -0.0029 ± 0.0011 |
| Sunday or Monday, three left | 8,721 | 0.0596 | -0.0010 ± 0.0011 | -0.0022 ± 0.0014 |
| Sunday or Monday, four to six left | 18,391 | 0.0898 | -0.0008 ± 0.0010 | -0.0032 ± 0.0013 |
| One game left, halftime | 17,865 | 0.1418 | -0.0078 ± 0.0016 | -0.0114 ± 0.0020 |
| One game left, start of Q4 | 17,865 | 0.1045 | -0.0098 ± 0.0016 | -0.0182 ± 0.0022 |
| One game left, 5 minutes left | 17,865 | 0.0617 | -0.0105 ± 0.0015 | -0.0195 ± 0.0021 |

On a real Sunday the lead is small because most of the uncertainty sits in games that have not started, where the model is only level. The lead is largest in close matchups: with one game left and our formula's favorite below 65%, it is 0.0206 ± 0.0021, and with that favorite at 97% or more, 0.0022 ± 0.0005. The model was ahead of our formula at halftime, at the start of the fourth quarter, and with five minutes left in each of the five seasons.

**The margin.** At halftime the model's expected margin misses by 16.7 points on average against the formula's 17.3, and with one game left at the start of the fourth quarter by 3.8 against 4.0. At kickoff both miss by 24.0.

**Where the methods disagree**, taking the side the model likes more:

| | Apart by | Share of matchups | Model says | Formula says | Won |
| --- | --- | ---: | ---: | ---: | ---: |
| All games at one point | 10 to 20 points | 11.6% | 60.9% | 47.3% | 59.7% ± 1.5% |
| | 20 or more | 2.5% | 64.5% | 39.5% | 65.0% ± 3.2% |
| A real Sunday and Monday | 10 to 20 | 6.7% | 61.5% | 48.4% | 59.3% ± 2.1% |
| | 20 or more | 0.7% | 69.7% | 43.9% | 69.9% ± 3.9% |
| One game left | 10 to 20 | 13.9% | 63.0% | 49.2% | 61.6% ± 1.0% |
| | 20 or more | 5.8% | 73.0% | 43.8% | 73.1% ± 1.3% |

Where they differ by 10 to 20 points the model is the better guide but runs one or two points high.

**Calibration.** With all games at one point, favorites the model put at 64.9%, 74.9%, 85.0%, and 93.8% won 64.3%, 74.6%, 84.9%, and 93.7% of the time. Our formula is as well calibrated there and on a real Sunday, and loses by not telling matchups apart. With one game left it is too sure of heavy favorites: those it put at 99.5% won 98.0% ± 0.2%, where the model's won 99.3% ± 0.1%. ESPN's is too timid with many games left, its 64.4% favorites winning 74.7%, and far too sure with one left, its 93.8% favorites winning 82.6%.

The gain is in the expected points and, late in one game, in the shape of the outcomes. With all games at halftime, giving the formula the model's margin closes almost the whole gap. With one game left and five minutes to play it closes a third.

## Special situations

The chance of another touchdown or field goal by one club, overtime included. "Prorated" is the pregame projection times the clock left, as a rate.

| Situation | Clubs | Model | Prorated | Happened |
| --- | ---: | ---: | ---: | ---: |
| Needs a touchdown, last 2:00: touchdown | 329 | 29.8% | 5.8% | 35.0% ± 4.9% |
| The club defending there | 329 | 4.0% | 6.3% | 4.9% ± 2.6% |
| The same, last 0:30 and inside the 20 | 57 | 47.1% | 1.4% | 52.6% ± 12.9% |
| The club defending there | 57 | 4.1% | 1.5% | 3.5% ± 4.7% |
| Needs a field goal, last 2:00: field goal | 253 | 32.7% | 4.1% | 34.8% ± 5.9% |
| Tied, last 2:00: field goal | 130 | 49.0% | 4.1% | 53.1% ± 8.8% |
| Leads by 1 to 8, last 2:00: touchdown | 499 | 4.2% | 5.8% | 4.0% ± 1.7% |
| The club defending there | 499 | 5.0% | 5.2% | 5.4% ± 1.9% |
| Fourth down, trails by 1 to 8, last 5:00: touchdown | 401 | 19.7% | 7.6% | 24.2% ± 4.4% |
| Trails by 9 to 16, last 5:00: touchdown | 388 | 38.5% | 12.8% | 38.1% ± 4.6% |
| The same: field goal | 388 | 12.1% | 10.0% | 19.3% ± 4.0% |
| 17 or more apart in Q4, club on defense: field goal | 418 | 20.5% | 27.3% | 13.9% ± 3.3% |

**Confident calls on touchdowns hold up.** Pooling the situations of the last five minutes, clubs the model gave a 0.2%, 2.0%, 6.2%, 16.1%, 35.3%, 59.7%, and 81.3% chance of a touchdown scored one 0.3%, 2.9%, 7.1%, 16.7%, 37.0%, 61.2%, and 79.4% of the time. Clubs the clock put at 0.5% scored 4.8% of the time. Field goals are looser in the middle: 16.6% stated went with 20.9% ± 3.3%, and 32.9% with 37.7% ± 4.8%.

Four rows are off by more than their intervals:

- **Late touchdowns by a club that needs one are too rare**, by 5.2 ± 4.3 points in the last two minutes and by 4.5 ± 4.2 on fourth down in the last five. Trailing quarterbacks come out low with them: 0.59 ± 0.46 points when a touchdown is needed, 0.64 ± 0.41 on those fourth downs, and 0.55 ± 0.50 when down 9 to 16.
- **Field goals** by a club down 9 to 16 late are too rare, and those by the club on defense in a blowout too common. Both move a kicker by about a quarter of a point.

With this many rows, one or two would fall outside by chance.

**After a quarterback change.** At the first down after three straight passes by somebody other than the projected starter, startable backs, receivers, and tight ends of that club go on to score 2.80 points against 3.69 modelled, high by 0.90 ± 0.31 (747 players, 220 clubs). With the score within 16 it is 4.18 against 5.19, high by 1.01 ± 0.46. The model is high in each of the five seasons. At the start of every game's fourth quarter the same positions on the club with the ball are high by 0.11 ± 0.12. The simulated plays depend on the pregame inputs alone, and a change of passer changes only who is credited. The model still beats the formula there, since it stops crediting the benched starter. #978 has the fix.

## Players at kickoff

Points for 9,623 quarterbacks, backs, receivers, and tight ends: ESPN 13.52, model 13.00, actual 13.02. The model's distributions beat the formula's by 0.056 ± 0.017 points of CRPS (the continuous ranked probability score, which measures the whole distribution's error in points), out of 4.2.

**About half of a disagreement is borne out.** Regressing the result less ESPN's projection on the model's figure less ESPN's gives 0.52 (0.35 to 0.68) for all four positions: 0.71 for quarterbacks, 0.52 for backs, 0.42 for tight ends, 0.35 (0.01 to 0.67) for receivers. A move half borne out leaves the squared error where it was, which fits the model being only level before kickoff.

**The quarterback range** is slightly narrow, far less than the 73% the first pass found. The middle 80% held 78% of quarterbacks at kickoff, and at the start of the second quarter 79% of those with the ball and 76% of the others. The model's spread runs 2% to 7% short of its actual misses at kickoff, depending on the position, too little to show in the calibration above.

**The receiver gap** is mostly ESPN's. It projected 13.51 for receivers who scored 13.12. The model had 13.30, high by 0.18 ± 0.28. Quarterbacks and tight ends run low, by 0.46 ± 0.40 and 0.49 ± 0.38.

### Do the changes to ESPN's totals help?

The model changes ESPN's club totals before simulating, by what past misses teach, and corrects the simulation toward the result. Each step switched off in turn, at kickoff unless noted, same players. CRPS with the step less without it, so negative means the step helps:

| Step | QB RB WR TE | Projected 19 or more | Its moves borne out |
| --- | ---: | ---: | ---: |
| All changes to eight main club totals | -0.006 ± 0.007 | -0.013 ± 0.028 | 0.73 (0.36 to 1.12) |
| Only those from ESPN's past misses | 0.000 ± 0.005 | +0.006 ± 0.026 | 0.54 (0.08 to 1.00) |
| The gap between the two clubs | -0.006 ± 0.005 | -0.024 ± 0.021 | 1.04 (0.62 to 1.50) |
| The simulation's correction toward its totals | -0.041 ± 0.011 | -0.133 ± 0.059 | 1.26 (1.05 to 1.47) |
| Players' shares of the work | -0.008 ± 0.004 | +0.002 ± 0.018 | 1.28 (0.82 to 1.74) |
| Use so far, at the start of Q4 | -0.015 ± 0.005 | -0.022 ± 0.014 | 1.17 (0.91 to 1.44) |

**The correction learned from past misses gives no measurable gain overall.** With it on, the Brier score is better by 0.0000 ± 0.0001 with one game left and by 0.0002 ± 0.0002 on a real Sunday and Monday, so the model leads our formula either way. A change made to both lineups mostly cancels. It takes quarterbacks from 17.43 to 17.09, against 17.55 scored. It may help elsewhere: kickers by 0.011 ± 0.010 points of CRPS out of 2.58, and receivers' average error falls from 0.32 to 0.18. `docs/season-model.md` allows a departure from ESPN's projections where it improves predictions on held-out seasons, and overall this one does not (#982).

The other steps help or make no difference.

The steps together do squeeze clubs toward the middle. For the seventh of clubs ESPN projects highest, passing and rushing points go from 40.1 projected to 38.0 aimed at to 37.4 drawn, and those clubs scored 39.9 ± 1.1. A point more drawn went with 1.33 (1.20 to 1.45) more scored. Dividing by ten the penalty that keeps the simulation short of its aim closes the second step (37.9 drawn) but not the forecast error: CRPS moves by +0.001 ± 0.004 and the matchup Brier score by +0.0003 ± 0.0004 at kickoff and +0.0005 ± 0.0004 at the start of the second quarter. It is not worth changing on this evidence.

## What ESPN's projections miss

Startable quarterbacks, backs, receivers, and tight ends who appeared, 2018 on, result less projection, in every game with a projection and not only those the replay could use. These counts use nflverse's betting lines and snap counts, read December 27, 2026.

| | 2018 to 2020 | 2021 to 2026 |
| --- | ---: | ---: |
| Everyone | -0.02 ± 0.26 | -0.48 ± 0.16 |
| Quarterback finished the game | +0.85 ± 0.68 | -0.02 ± 0.39 |
| Quarterback replaced for the last three passes | -7.95 ± 2.33 | -7.89 ± 1.48 |
| Favored by 7 or more | +0.60 ± 0.57 | -0.01 ± 0.43 |
| Underdog by 7 or more | -0.89 ± 0.55 | -1.03 ± 0.40 |
| 49 points or more expected in the game | +0.04 ± 0.50 | -0.15 ± 0.39 |
| Under 41 expected | -0.95 ± 0.81 | -0.81 ± 0.34 |

**An average learned from the past fits this poorly.** The overall amount was nothing in the first period and half a point in the second, though negative in every season since 2021. What held in both is which games fall below the rest.

- **Games cut short.** Quarterbacks were replaced in 8% of their games from 2021 on, and those games hold the whole of their miss. Backs who played under half their usual snaps, in 5% of games, fell 7.9 points short, receivers 9.3 in 3%, and tight ends 7.3 in 3%. **Inferred:** ESPN projects a full game. The simulation already has quarterbacks leave games, so a correction on top counts them twice. It has no other position leave hurt. **Untested:** whether adding that would improve the chances.
- **The kind of game.** Since 2021 ESPN has been about right for big favorites and in games expected to be high scoring, and about a point high for big underdogs and in low-scoring ones. Moving projections by amounts learned on earlier seasons barely helps our formula's Brier score. A flat amount per position improved it by 0.0004 ± 0.0001 with one game left, in its first half, and by nothing over a real Sunday and Monday. Adding the betting line improved it by a further 0.0003 ± 0.0002 and 0.0001 ± 0.0002. Simulating the plays adds 0.0033 to 0.0078 in that same half. The test is not kept as a script, and ADR 0011 rules out adjusting for betting.

A player who is pulled for playing badly also counts as cut short, so these groups describe the misses and do not prove their cause.

## This season's top players

Players ESPN projects at 19 or more, at kickoff:

| Season | Players | ESPN | Actual | Fit on 2018 to 2021 | Fit for the season | Fit on 2018 to 2025, installed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2022 to 2025 | 786 | 21.1 | 19.8 | 20.0 | 19.8 | 19.6 |
| 2026 | 197 | 21.2 | 20.7 | 19.7 | 19.4 | 19.4 |

The installed fit learned from the 2022 to 2025 results in its first row, so only 2026 tests it.

- **Most of it is the season.** On the same 2026 games the older fit is low too, by 0.99 ± 1.33 where the installed one is low by 1.35 ± 1.34. ESPN itself is only 0.4 above these players' results this season, against 1.3 in the four before.
- **The fits differ by the same amount for everyone.** The installed fit is 0.35 to 0.38 points below the older one for players projected at 19 or more, 16 to 19, 13 to 16, and 10 to 13 alike, so nothing in it singles out top players. It lowers passing more: 6.6 yards for an average club against 5.1. The 2022 to 2025 results do not tell the two levels apart: the older fit is high by 0.20 ± 0.70 for these players, and each season's own by 0.03 ± 0.71.
- **Too few games to call 2026 different.** The installed fit's interval only just misses zero, in one season of five, and the other seasons miss by -0.5 to +0.6. This season's players projected at 16 to 19 are off by 0.10 ± 0.59.

Verdict: too few games, with no flaw found in the fit that singles these players out. 2026 alone cannot rule out a miss of up to 2.7 points.

## How steady is the percentage?

One standard deviation between separate samples, in percentage points, for 96 matchups with every game at halftime and a chance between 25% and 75%. "Two parts" pairs every run of half the games with every run of the rest, as the matchup page does with its locked and open games. "Every game" pairs every run of every game.

| Runs | As drawn | Two parts | Every game |
| ---: | ---: | ---: | ---: |
| 1,000 | 1.58 | 1.26 | 1.24 |
| 2,000 | 1.09 | 0.90 | 0.87 |
| 4,000 | 0.77 | 0.63 | 0.61 |
| 10,000 | 0.48 | 0.39 | 0.38 |

Pairing two parts is worth about half again as many runs, and pairing every game adds almost nothing more. The page's own split depends on which lineups are still open, so its gain varies.

## With the shipped fit only

2022 to 2025 with the 2018 to 2021 fit throughout, the model's Brier score less our formula's: -0.0001 ± 0.0009 at kickoff, -0.0076 ± 0.0017 with all games at halftime, and with one game left -0.0096 ± 0.0016 at the start of the fourth quarter and -0.0101 ± 0.0015 with five minutes left. When 20 points or more apart with one game left, the model said 72.3%, the formula 43.3%, and 72.2% ± 1.5% won.

## Final scores and winners

Added January 1, 2027, for #1018, with `--kind scores`. It covers 1,202 games: the 2022 to 2025 games above and 2026's through Week 16, from files fetched that day. The shipped fits are used, so 2022 to 2025 are drawn from the one on 2018 to 2021. Scores include overtime. Games at a neutral site are now simulated as such, which moves no position's error at kickoff measurably.

**Derived.** At kickoff the model trails the closing line, is level with the score ESPN projects on the winner and the margin, and beats it on the total. What it lacks against the line is therefore mostly what ESPN's projections lack. Each rival is given the spread of its own misses from 2018 to 2021. Differences are the model's score less the other's, and lower is better.

| At kickoff | Model | Less the closing line | Less ESPN's projected score | Less home advantage or the usual total |
| --- | ---: | ---: | ---: | ---: |
| Winner, Brier score | 0.2218 | +0.0109 ± 0.0046 | +0.0017 ± 0.0045 | -0.0259 ± 0.0060 |
| Home margin, CRPS | 7.12 | +0.19 ± 0.08 | -0.02 ± 0.08 | -0.63 ± 0.15 |
| Total, CRPS | 7.45 | +0.19 ± 0.07 | -0.08 ± 0.05 | -0.31 ± 0.14 |

**Derived.** During a game the winner gives no sign of a flaw in the clock, play calling, or scoring. The model beats nflverse's win chance without the betting line through the start of the fourth quarter and matches it after. It is behind the one with the line until then and level by two minutes left.

| First down at or after | Model | Less nflverse's | Less nflverse's with the line | Margin missed by | Total missed by |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kickoff | 0.2218 | | | 9.8 | 10.4 |
| Start of Q2 | 0.1999 | -0.0164 ± 0.0047 | +0.0069 ± 0.0045 | 8.9 | 9.1 |
| Halftime | 0.1602 | -0.0089 ± 0.0036 | +0.0033 ± 0.0032 | 7.3 | 7.5 |
| Start of Q4 | 0.1293 | -0.0024 ± 0.0023 | +0.0029 ± 0.0025 | 5.5 | 6.0 |
| 5 minutes left | 0.0979 | -0.0007 ± 0.0019 | +0.0022 ± 0.0022 | 3.2 | 3.9 |
| 2 minutes left | 0.0771 | -0.0007 ± 0.0017 | +0.0004 ± 0.0019 | 2.0 | 2.4 |

**Derived.** The model has home teams winning by 0.75 points where they won by 2.02, short by 1.27 ± 0.72, and each point of margin it forecasts went with 1.17 real ones (1.02 to 1.33). Both come from 2022 to 2025. In 2026, drawn from the installed fit, neither shows, though one season is too few to rule them out. #1051 follows it up. Totals lean the other way: a point more of forecast went with 0.80 more scored (0.64 to 0.96), so they are spread a little too wide.
