# Do players who play through an injury do less than ESPN projects?

**Research date** January 1, 2027.

**Status** Dated evidence for #880. It changes no forecast.

**Derived.** Yes, and ESPN's projection does not allow for it. Regulars who played while Questionable scored 13.2% ± 3.3% less than healthy players with the same projection. It is not an even cut:

- **A bit under half of it is more games in a limited role.** They played under 70% of their usual snaps in 18.7% of games, against 6.7% for healthy players.
- **In their usual role, backs scored about as usual and receivers did not.** Receivers got their usual targets and made less of them, touchdowns above all. Tight ends are too few to tell.
- **Not practicing is the worst sign.** Those players were a quarter short.
- **An injury that is over is little reason to expect less.** Players with no designation and no limited practice were about 5% short in their first three games back after an absence. From the fourth on, there was nothing to see.

Too few Questionable players practiced in full to say whether they dip.

## Method

[`limited.py`](../../tools/espn-projection-model/README.md#limitedpy) reproduces everything below except the 2026 check and the trial in the game model. It reads ESPN's season files, and nflverse's snap counts, injury reports, and play by play, for 2018 to 2025.

A *regular* played at least half of his offense's snaps in the median of his last four games this season, and is projected for at least 6 PPR points. That median is also his usual share. Week 1 and the last week are left out, as are players who took no offensive snap. *Healthy* means not on the injury report and no game missed this season. *In doubt* means Questionable without a full last practice. It includes 12 games with no practice on record. Each result is set against what healthy players at his position with his projection scored. Intervals are 95% and treat a week as one observation.

**Limits.** The injury report holds the last practice only, not the whole week's. A missed game counts whatever the reason, a traded player's only where both clubs played, and rest listed as a missed practice is not separated. Many groups were looked at, so a single small row proves little. These were not studied: routes run, returns within a game (#998), and teams resting players (#1029).

## Who it happens to

**Derived.** "In his usual role" leaves out the limited games, so the healthy row to compare with is not zero.

| | Games | Points | Carries and targets | Limited role | Points in his usual role |
| --- | ---: | ---: | ---: | ---: | ---: |
| Healthy | 10,102 | 0.0% ± 1.4% | 0.0% ± 0.8% | 6.7% | +2.8% ± 1.5% |
| QB | 2,071 | | | 3.1% | +1.8% ± 2.2% |
| RB | 1,782 | | | 11.7% | +4.3% ± 2.5% |
| WR | 4,586 | | | 6.8% | +3.0% ± 2.0% |
| TE | 1,663 | | | 5.7% | +2.4% ± 3.6% |
| **Questionable** | 1,053 | -13.2% ± 3.3% | -6.4% ± 2.8% | 18.7% | -5.2% ± 3.8% |
| QB | 87 | -12.9% ± 11.3% | -3.6% ± 6.9% | 8.0% | -6.9% ± 11.2% |
| RB | 199 | -6.8% ± 6.5% | -5.5% ± 4.3% | 23.1% | +2.9% ± 7.2% |
| WR | 615 | -15.7% ± 4.7% | -8.4% ± 2.9% | 18.5% | -8.0% ± 4.8% |
| TE | 152 | -13.8% ± 10.8% | -10.6% ± 8.4% | 19.7% | -4.4% ± 12.2% |
| Did not practice | 118 | -25.5% ± 7.8% | -5.0% ± 7.9% | 22.9% | -17.7% ± 8.8% |
| Limited practice | 745 | -12.4% ± 4.0% | -6.4% ± 3.3% | 18.9% | -4.4% ± 4.6% |
| Full practice | 178 | -9.4% ± 10.1% | -7.1% ± 7.4% | 15.7% | -0.9% ± 10.5% |
| Full practice, played last game | 113 | -4.7% ± 11.6% | -3.0% ± 7.2% | 8.0% | -1.7% ± 11.7% |
| Played last game | 800 | -13.0% ± 3.6% | -5.8% ± 2.8% | 16.0% | -6.8% ± 4.1% |
| Missed last game | 253 | -14.1% ± 7.9% | -8.6% ± 6.8% | 27.3% | +1.1% ± 9.4% |
| Limited role last game | 181 | -12.4% ± 7.7% | -5.1% ± 6.4% | 22.7% | -3.4% ± 8.5% |
| Projected 15% or more below his recent games | 137 | -7.5% ± 10.3% | -7.8% ± 8.2% | 27.7% | +2.4% ± 12.4% |
| **No game status** | | | | | |
| Practice limited or missed | 794 | -7.9% ± 3.9% | -4.8% ± 3.0% | 10.5% | -3.7% ± 4.1% |
| Listed, full practice, never absent | 1,771 | -3.4% ± 2.7% | -1.3% ± 1.7% | 6.8% | -0.2% ± 2.8% |
| First game back\* | 431 | -5.6% ± 6.8% | -5.4% ± 3.5% | 16.2% | +0.6% ± 7.3% |
| First game back after missing four or more\* | 67 | -3.7% ± 13.3% | -4.2% ± 7.2% | 26.9% | +3.2% ± 15.8% |
| Second or third game back\* | 977 | -5.3% ± 3.9% | -3.0% ± 2.4% | 9.0% | -0.4% ± 4.1% |
| Fourth game back or later\* | 1,923 | -1.2% ± 2.7% | -1.7% ± 1.6% | 7.6% | +2.4% ± 2.8% |
| Unlisted, any earlier absence | 2,536 | -1.9% ± 2.5% | -1.7% ± 1.5% | 8.6% | +2.2% ± 2.6% |
| Unlisted, missed only his club's first games | 773 | -7.1% ± 4.2% | -3.5% ± 2.3% | 8.0% | -3.4% ± 4.4% |

\* Unlisted, or listed with a full last practice. Missing four or more games stands in for a return from reserve.

- The first three games back after an absence are 5.4% ± 3.5% short. In the first it is mostly more limited roles, and in the next two no one cause stands out.
- Players who missed only the start of the season did fall short. That group mixes injuries, suspensions, and players who had just won a job, so it says little about health.
- ESPN barely lowers a Questionable player's projection: the median is level with his last four games, and 6% lower after a missed game, where a healthy player's is 2% higher.
- The kind of injury did not clearly separate them. The commonest were ankles (-14.2% ± 8.9% over 174 games), knees (-14.7% ± 10.8% over 150), and hamstrings (-16.9% ± 9.3% over 107).

Whole results show the same shape. Under a third of his projection is a very quiet game, and over 125% a big one:

| | Healthy, very quiet | Questionable, very quiet | Healthy, big | Questionable, big |
| --- | ---: | ---: | ---: | ---: |
| QB | 5.8% | 19.5% | 27.3% | 21.8% |
| RB | 8.0% | 13.6% | 27.5% | 22.6% |
| WR | 15.0% | 22.6% | 30.3% | 22.1% |
| TE | 15.2% | 24.3% | 32.7% | 24.3% |
| All | 11.9% | 20.9% | 29.6% | 22.5% |

## What happens in those games

**Derived.** Of a Questionable player's shortfall, in percentage points:

| | More limited roles | Less within them | Less in his usual role |
| --- | ---: | ---: | ---: |
| All | 5.7 | 1.3 | 6.6 |
| RB | 4.7 | 1.2 | 1.1 |
| WR | 5.9 | 1.1 | 9.0 |
| TE | 6.5 | 1.5 | 5.5 |

**A limited role** is the kind of game a healthy player sometimes has, only more frequent. By quarter, they got 72%, 72%, 46%, and 34% of their expected carries and targets, and healthy players in one got 83%, 72%, 51%, and 30%. On average they have less work from the start, and lose more of it late. A new injury explains little of it. Among the 607 games of backs, receivers, and tight ends checked for an exit, [announced or looked up](../../tools/espn-projection-model/README.md#exitspy), they left hurt in 8.6%, against 6.4% for healthy players. In the others they still scored 9.4% ± 4.3% less.

**Receivers in their usual role** made less of the same targets:

| | Targets | Catches | Yards | Touchdowns | Targets in the end zone |
| --- | ---: | ---: | ---: | ---: | ---: |
| Questionable | +0.1% ± 3.4% | -2.6% ± 4.3% | -6.1% ± 5.1% | -22.8% ± 13.5% | -0.2% ± 13.2% |
| Healthy | +3.1% ± 1.6% | +3.0% ± 1.9% | +3.0% ± 2.2% | +2.8% ± 4.8% | +4.0% ± 4.1% |

Over all their games, touchdowns were 32% ± 15% short in 2018 to 2021 and 28% ± 19% in 2022 to 2025. In their usual role they were thrown to in the end zone about as often, so luck may be part of it. **Untested:** whether they are slower, or used differently.

## Did ESPN's archive change after kickoff?

**Derived.** Not enough to matter. Weeks 6 to 16 of 2026 were recorded as they happened. Of 94 Questionable players who played and were projected for at least 6 points, one had an archived projection that differed from the last one before kickoff by 0.1 points or more, and none by 0.5. They scored 11.9% ± 10.8% less than the lines from before kickoff said, against unlisted players, in a season no other number here uses.

ESPN withdrew a projection and restored it before kickoff for 18 players who then played. They scored 171 of the 211 points projected, too few to study apart.

## Can it be forecast?

**Derived.** The chance of a limited role can. Being in doubt improved its prediction on the seasons left out of the fit (log loss -55.0 ± 23.6), in seven of eight. Having also missed the last game added nothing clear (-2.6 ± 5.1).

| Chance of a limited role | Healthy | In doubt |
| --- | ---: | ---: |
| RB | 11.3% | 27.7% |
| WR | 6.8% | 18.0% |
| TE | 6.2% | 16.7% |

**Trial.** The game model was tried with two small causes, with inputs fitted on 2018 to 2021. Every 2022 to 2025 game was drawn from kickoff 1,024 times, with the model's own injuries on.

1. *Limited role.* In the extra share of runs, a player in doubt sits out part of his club's snaps, more of them late. His teammates take that work. His other runs do not change.
2. *Receivers' touchdowns.* A receiver in doubt is also off the field for 28% of touchdown plays.

They are set against cutting everyone in doubt by the average, 15%. The 270 players are regulars among each week's 40 highest projected backs and receivers and 16 tight ends. The code for this is not in the repository.

| | Now | Limited role | Both | Even cut | Real |
| --- | ---: | ---: | ---: | ---: | ---: |
| Average points | 13.4 | 12.5 | 12.0 | 11.3 | 11.6 |
| RB (72) | 14.5 | 13.2 | 13.2 | 12.2 | 13.7 |
| WR (154) | 13.7 | 13.0 | 12.0 | 11.6 | 11.1 |
| TE (44) | 10.3 | 9.8 | 9.8 | 8.7 | 10.2 |
| Under a third of his projection | 10.7% | 14.0% | 14.8% | 14.1% | 18.1% |
| Over 125% of it | 28.3% | 25.2% | 22.5% | 18.0% | 20.7% |
| CRPS, change | | -0.090 ± 0.055 | -0.156 ± 0.092 | -0.116 ± 0.123 | |

- Both causes improved the forecast over all 270, and the second added to the first (-0.066 ± 0.048). By position, the gain is clear for receivers alone: -0.132 ± 0.080 with the first and -0.248 ± 0.160 with both, against -0.028 ± 0.168 for backs and -0.043 ± 0.091 for tight ends.
- The even cut is not clearly worse overall, but takes too much from backs and tight ends, and from good games.
- With the first cause, the 108 teammates whose averages moved by more than 0.05 points were forecast about as well as before (+0.009 ± 0.033).

**A player with no designation should not be marked down for having missed the last game.** An earlier version of the trial gave those players a limited role too. Their forecasts were no better (+0.028 ± 0.072, 110 players), and they averaged 12.9 points where the model already expected 12.2. Nothing was tried for the next two games back, or for players with no designation who were limited in practice or missed it, who do dip.

## What it changes

**Derived.** In 5,400 sampled matchups, a lineup with a player in doubt won 1.0 points less often with the first cause and 1.7 with both. In 90% of them the change was between 4.3 less and 1.0 more with both. The Brier score improved by 0.0007 ± 0.0005 and 0.0014 ± 0.0008.

It matters most in a close choice. A back, receiver, or tight end in doubt scored less than the healthy players ESPN had up to a point below him:

| ESPN has him ahead by | In doubt, outscored them by | Healthy, outscored them by |
| --- | ---: | ---: |
| 0 to 1 | -1.26 ± 0.83 | +0.54 ± 0.14 |
| 1 to 2 | +0.15 ± 0.66 | +1.48 ± 0.19 |
| 2 to 3 | +0.70 ± 0.74 | +2.52 ± 0.23 |

This is for those who did play. The chance he sits is [separate](nfl-designation-sit-rates.md). Waiting for a later game against starting somebody earlier was not tested, since simulated managers do not decide at each kickoff yet (#743). The change to the model is #1059.
