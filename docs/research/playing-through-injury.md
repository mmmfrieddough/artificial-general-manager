# Do players who play through an injury do less than ESPN projects?

**Research date** January 1, 2027.

**Status** Dated evidence for #880. It changes no forecast.

**Derived.** Yes, and ESPN's projection does not allow for it. Regulars who played while Questionable scored 12.4% ± 3.4% less than healthy players with the same projection. It is not an even cut:

- **About half of it comes from a minority of games.** They had a limited role, under 70% of their usual snaps, in 17.8% of games, against 6.4% for healthy players. That accounts for 6.8 points of the shortfall, and producing less on the same snaps for 5.8.
- **In the rest, backs scored as usual.** Tight ends were close to it, within a wide margin. Receivers still scored less, mostly through fewer touchdowns.
- **The last practice matters.** A Questionable player who practiced in full and had played his last game showed no clear dip.
- **Having been hurt before is not a reason to expect less.** Players with no designation, and no practice missed or limited in the last report, scored 2.5% ± 1.9% less, and nearly all of them kept their usual role. The first game back is the exception in role, not clearly in points.

## Method

[Reproduce with](../../tools/espn-projection-model/README.md#limitedpy) ESPN's season files, and nflverse's snap counts, injury reports, and play by play, for 2018 to 2025.

A *regular* played half his offense's snaps or more, on average over his last four games this season, and is projected for at least 6 PPR points. Week 1 and the last week are left out, as are players who took no offensive snap. *Healthy* means not on the injury report and no game missed since his first this season. Each result is set against what healthy players at his position with his projection scored. Intervals are 95% and treat a week as one observation.

**Limits.** The injury report holds the last practice only, not the whole week's. A missed game counts whatever the reason. Many groups were looked at, so a single small row proves little.

## Who it happens to

**Derived.** "The rest" are the games outside a limited role. Healthy players score +2.8% in theirs, so that is the figure to compare with.

| | Games | Points | Carries and targets | Limited role | Points in the rest |
| --- | ---: | ---: | ---: | ---: | ---: |
| Healthy | 10,845 | 0.0% ± 1.3% | 0.0% ± 0.7% | 6.4% | +2.8% ± 1.4% |
| Questionable | 1,040 | -12.4% ± 3.4% | -5.8% ± 2.8% | 17.8% | -4.8% ± 3.8% |
| QB | 87 | -11.9% ± 11.4% | -3.2% ± 7.0% | 6.9% | -6.4% ± 11.2% |
| RB | 193 | -5.6% ± 6.7% | -4.8% ± 4.4% | 21.8% | +3.3% ± 7.4% |
| WR | 610 | -15.1% ± 4.7% | -7.9% ± 2.9% | 18.0% | -7.6% ± 4.8% |
| TE | 150 | -12.3% ± 11.1% | -9.5% ± 8.4% | 18.0% | -4.0% ± 12.3% |
| Did not practice | 118 | -24.5% ± 7.8% | -4.5% ± 7.9% | 19.5% | -17.4% ± 8.3% |
| Limited practice | 733 | -11.6% ± 4.1% | -5.9% ± 3.3% | 18.1% | -3.9% ± 4.7% |
| Full practice, played last game | 112 | -3.4% ± 11.7% | -1.9% ± 7.2% | 7.1% | -0.9% ± 11.7% |
| Full practice, missed last game | 64 | -16.8% ± 17.4% | -14.6% ± 13.2% | 31.2% | +2.5% ± 20.9% |
| Missed last game | 247 | -13.3% ± 8.0% | -8.1% ± 6.9% | 26.7% | +1.3% ± 9.4% |
| **No designation, unlisted or full practice** | 5,179 | -2.5% ± 1.9% | -1.8% ± 1.0% | 7.5% | +1.0% ± 1.9% |
| On the report, played last game | 2,379 | -3.8% ± 2.3% | -1.6% ± 1.5% | 6.8% | -0.6% ± 2.5% |
| First game back | 417 | -3.9% ± 7.0% | -4.6% ± 3.6% | 14.4% | +1.7% ± 7.3% |
| Second or third game back | 969 | -4.1% ± 4.0% | -2.7% ± 2.3% | 8.0% | +0.4% ± 4.1% |

The quarterbacks are too few to say anything about. The carries and targets column counts passes and carries for them.

The type of injury did not separate them. Hamstrings had a limited role most often, 24.5% of 106 games, within the range of the others.

## What happens in those games

**Derived.** A limited role is the same kind of game a healthy player sometimes has, only more frequent. Against his expected carries and targets, a Questionable player in one got 69% of a quarter's share in the first, then 74%, 47%, and 32%. Healthy players in theirs got 80%, 69%, 48%, and 30%. Some start with less work and some stop early.

Few are confirmed new injuries. In the [looked-up exits](../../tools/espn-projection-model/README.md#exitspy), 27 of the 1,040 left hurt, 2.6%, against 0.8% of healthy players. So they are hurt again more often, but without any of the looked-up exits they still scored 10.6% less.

**Derived.** Receivers also produced less from the same snaps, 9.0 of their points shortfall. On 85% or more of their usual snaps, targets were +3.3% ± 3.8%, catches -0.1% ± 4.8%, and touchdowns -21.7% ± 13.5%, where healthy receivers had +5%, +5%, and +3%. Touchdowns fell short by about 30% overall in both 2018 to 2021 and 2022 to 2025. Their targets in the end zone fell only 10% ± 11%, so part of it may be luck. **Untested:** whether the hurt receivers are slower, or used differently near the goal.

## Did ESPN's archive change after kickoff?

**Derived.** Not enough to matter. Week 6 to 16 of 2026 were recorded as they happened. Of 94 Questionable players projected for at least 6 points who played, one had an archived projection that differed from the last one before kickoff by 0.1 points or more. None differed by 0.5. They scored 11.9% ± 10.8% less than the lines recorded before kickoff said, against unlisted players, in a season no number above uses. The ten who did not practice scored 48% ± 23% less, and the 29 who practiced in full 6% ± 23% less.

## Can it be forecast?

**Derived.** The chance of a limited role can. Being Questionable without a full practice, and having also missed the last game, improved its prediction on each season left out of the fit (log loss -51.7 ± 22.5).

| Chance of a limited role | Healthy | In doubt, played last game | In doubt, missed it |
| --- | ---: | ---: | ---: |
| RB | 11.7% | 25.3% | 35.6% |
| WR | 6.6% | 15.2% | 22.6% |
| TE | 6.0% | 13.9% | 20.9% |

The game model was then tried with it: the chance fitted on 2018 to 2021, and every 2022 to 2025 game drawn from kickoff 1,024 times. In a run where the player is limited, he sits out part of his club's snaps and his teammates take that work. The share of snaps he keeps by quarter was set from all eight seasons. This trial is not in the repository. There were 295 startable players, Questionable and short of a full practice.

| | Model now | Chance of a limited role | Cut by the average | Real |
| --- | ---: | ---: | ---: | ---: |
| Average points | 13.2 | 12.3 | 11.2 | 11.4 |
| Under a third of his projection | 10.9% | 14.6% | 14.1% | 19.0% |
| Over 125% of it | 28.2% | 25.2% | 18.5% | 21.0% |
| CRPS, change | | -0.096 ± 0.059 | -0.128 ± 0.113 | |

- Both improve the forecast, and which is better cannot be told apart (0.032 ± 0.064). The chance of a limited role closes about half of the gap and leaves most runs alone. The cut gets the average right, and takes too much from good games.
- Keeping him off a further fifth of scoring plays took the average to 11.8 and improved the forecast a little more. Its size was chosen after seeing these seasons, so it is a lead and not a result.
- **Players back with no designation should be left alone.** A first version gave them a chance too, for having missed the last game. Their forecasts were no better for it (+0.028 ± 0.072 over 110), and they averaged 12.9 points where the model already expected 12.2. In the same version, teammates who gained work showed no clear change in accuracy (+0.014 ± 0.030 over 194).

## What it changes

**Derived.** Lineups with such a player win 1.1 points less often on average in the trial, and from 2.9 less to 0.7 more in 90% of 5,900 sampled matchups. Brier scores improved by 0.0008 ± 0.0004.

It matters most in a close choice. A back, receiver, or tight end in doubt scored less than the healthy players ESPN had up to a point below him:

| ESPN has him ahead by | In doubt, outscored them by | Healthy, outscored them by |
| --- | ---: | ---: |
| 0 to 1 | -1.10 ± 0.71 | +0.55 ± 0.21 |
| 1 to 2 | +0.02 ± 0.70 | +1.46 ± 0.23 |
| 2 to 3 | +0.74 ± 0.76 | +2.53 ± 0.24 |

This is for those who did play. The chance he sits is [separate](nfl-designation-sit-rates.md). Waiting for a later game against starting somebody earlier was not tested, since simulated managers do not decide at each kickoff yet (#743). The change to the model is #1059.
