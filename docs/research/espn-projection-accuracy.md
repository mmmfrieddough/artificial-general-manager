# ESPN Weekly Projection Accuracy and Win Probability

**Research dates:** September 25 and 26, 2026 (§8, the win probability tests
against 2021 to 2025), and September 29 and 30, 2026 (everything else).
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Nothing here adjusts ESPN's projection or chooses a win probability
model; #423 decides the second.
**Method:** Every weekly projection and result ESPN still serves for seasons
2018 to 2025, and weeks 1 to 3 of 2026, read without credentials from ESPN's
PPR league template and set against each other. §1 has the read and the
definitions. §2 to §6 were each re-run independently from the stored reads
before they were recorded.

**Scope:** How far ESPN's weekly projection lands from the result, what that
means for ordering players, how it compares with other forecasts, and how well
a win probability built on it is calibrated. What the read returns, field by
field, and the quirks of each past season are owned by
`docs/research/espn-read-capability-matrix.md` §11.7 and §11.10 and are
referenced rather than restated. ESPN's own win probability formula is
reconstructed in `docs/research/espn-live-game-and-news-surface.md` §1.4.1.

## 1. The reads

**Observed.** One read per season, September 29, 2026:

```http
GET /apis/v3/games/ffl/seasons/{season}/segments/0/leaguedefaults/3?view=kona_player_info
Host: lm-api-reads.fantasy.espn.com
X-Fantasy-Filter: {"players":{"filterStatus":{"value":["FREEAGENT","WAIVERS","ONTEAM"]}}}
```

The filter carries no limit, so one response holds the whole pool with every
player's weekly projected and actual lines (`statSourceId` 1 and 0,
`statSplitTypeId` 1). `leaguedefaults/3` is ESPN's standard PPR template, and
its `appliedTotal` is the score both sides were compared on. The stored figure is ESPN's
last available projection. **Correction, December 23, 2026:** it can change
after kickoff (matrix §11.7). The historical results below measure archived
lines. Rechecking their sensitivity to the decision time is tracked in #914.

**Definitions.**

- A player **appeared** in a week when his actual line held any statistic
  beyond the team result (stats 155 to 157) and games played (210). A line
  holding stat 210 and nothing beyond the team result is an appearance with no
  statistic, and counts as a score of zero (§6).
- A player who did not appear is left out: his projection is not scored
  against a zero. A projection holding stat 210 alone, 2023's placeholder, is no
  projection.
- **Starters** are each week's top 12 QB, TE, K and D/ST and top 30 RB and WR
  by ESPN's projection, among players who appeared.
- **Miss** is the absolute difference between result and projection.
  **Error** is result minus projection, so a negative error means the player
  scored below it.

That gives 54,517 player-weeks for 2018 to 2025 with a projection, 15,120 of
them starters. Week 1 of 2023 is left out (matrix §11.10), and so is the
cancelled 2022 Buffalo at Cincinnati game. 2018 records no appearance without a
statistic and weeks 1 to 14 of 2021 almost none, so those seasons count fewer
zeros.

## 2. How far the weekly projection misses

**Derived.** A starter's typical miss is about six points, 44% of the mean
starter projection of 13.5, and it has not shrunk since 2018. Across every
projected player the mean miss is 4.29, pulled down by backups projected at a
point or two.

| Season | All players | Mean miss | Starters | Mean miss | 95% range | Mean error |
|---|---|---|---|---|---|---|
| 2018 | 6,146 | 4.55 | 1,836 | 6.03 | 5.77 to 6.28 | +0.14 |
| 2019 | 6,848 | 4.32 | 1,836 | 6.11 | 5.91 to 6.30 | -0.14 |
| 2020 | 6,937 | 4.32 | 1,836 | 5.93 | 5.73 to 6.13 | +0.02 |
| 2021 | 6,698 | 4.52 | 1,944 | 6.03 | 5.89 to 6.17 | -0.31 |
| 2022 | 7,102 | 4.18 | 1,944 | 5.75 | 5.50 to 6.03 | -0.32 |
| 2023 | 6,689 | 4.11 | 1,836 | 5.97 | 5.75 to 6.18 | -0.08 |
| 2024 | 7,041 | 4.18 | 1,944 | 5.92 | 5.70 to 6.15 | +0.06 |
| 2025 | 7,056 | 4.20 | 1,944 | 5.98 | 5.76 to 6.19 | -0.52 |
| 2026, weeks 1 to 3 | 1,300 | 4.21 | 324 | 6.16 | | -0.51 |

The range resamples whole weeks. A slope across seasons for starters is not
distinguishable from flat (p 0.29). The all-player figure dropped from 2022
because the NFL scored less: 86.9 to 91.7 offensive PPR points per team-game in
2018 to 2021, 82.6 to 84.6 after. Measured against the spread of actual scores
it is unchanged (p 0.92). ESPN's within-week rank correlation at a position sits
between 0.24 and 0.28 in every season.

By position, starters, 2018 to 2025:

| Position | Player-weeks | Mean projection | Mean miss | Miss over projection | Mean error | Beat projection | Middle 80% of errors | Missed by 10 or more |
|---|---|---|---|---|---|---|---|---|
| QB | 1,680 | 19.69 | 6.50 | 33% | -0.34 | 48.2% | -10.7 to +10.3 | 21.8% |
| RB | 4,200 | 15.05 | 6.40 | 43% | -0.51 | 42.3% | -9.7 to +10.4 | 19.7% |
| WR | 4,200 | 15.00 | 6.76 | 45% | -0.18 | 44.0% | -10.2 to +11.2 | 22.7% |
| TE | 1,680 | 11.56 | 5.62 | 49% | -0.21 | 43.2% | -8.3 to +9.2 | 12.9% |
| K | 1,680 | 8.37 | 3.53 | 42% | -0.09 | 45.3% | -5.5 to +5.8 | 2.2% |
| D/ST | 1,680 | 6.85 | 5.13 | 75% | +1.02 | 52.9% | -6.6 to +9.7 | 13.0% |

**Derived.** Across all starters the mean error is -0.15, with zero inside its
95% range, so the projection is an expected value. Results are skewed: a few
large games pull the mean up, so starters beat their projection in only 45% of
weeks. Two positions lean steadily. Starting RBs score half a point below
projection, below zero in all eight seasons. Starting D/STs score a point above
it: ESPN compresses defence projections, and one projected point is worth about
1.3 actual. That lean was larger in each of 2022 to 2025 (+1.2 to +1.6) than in
any of 2018 to 2021 (+0.3 to +0.8).

**Derived.** The ceiling ESPN's live matchup page adds, 1.7 times the
projection, is about the 88th percentile of starters' results: roughly the 95th
for QBs and the 74th for D/STs. Where results land for a given projection:

| Projected | Median result | Middle 80% of results | Player-weeks |
|---|---|---|---|
| QB 20 | 19.4 | 9.4 to 30.0 | 519 |
| RB 15 | 13.1 | 5.1 to 24.9 | 926 |
| RB 20 | 17.4 | 7.8 to 31.2 | 246 |
| WR 15 | 13.7 | 4.9 to 26.5 | 1,190 |
| WR 20 | 18.0 | 7.3 to 31.8 | 217 |
| TE 12 | 10.8 | 3.9 to 21.2 | 423 |
| K 8 | 8.0 | 3.0 to 14.0 | 1,102 |
| D/ST 7 | 7.0 | 0.0 to 17.0 | 655 |

**Derived.** Where a starter's miss comes from, as a share of its variance:

| Position | Volume | Efficiency | Touchdowns | Turnovers and other |
|---|---|---|---|---|
| QB | 20% | 19% | 52% | 9% |
| RB | 40% | 23% | 37% | 1% |
| WR | 46% | 28% | 26% | 0% |
| TE | 50% | 24% | 26% | 0% |

Volume is attempts, carries, targets and catches; efficiency is yards per
opportunity and catch rate.

## 3. Ordering players and setting lineups

**Derived.** Across 650,160 same-week, same-position pairs of startable
players, the higher-projected player scored more 52% of the time within a gap
of one point. A gap of about 1.4 points gave 55%, 2.8 gave 60% and 5.7 gave
70%. Half of all startable pairs sit within two points of each other.

**Derived.** Kickers are the exception: the week-to-week ordering of startable
kickers has a rank correlation of about 0.05, and giving every kicker the same
number does as well.

**Derived.** Across 280,000 simulated rosters, lineups set by ESPN's projection
scored 117.9 points a week. A random legal lineup scored 99.6 and a lineup
chosen with hindsight 137.8, so the projection captures 48% of the gap. Setting
lineups by season-to-date average scored 3.2 points a week less.

## 4. Against other forecasts

**Derived.** On the 27,373 player-weeks of 2019 to 2025 where every method had
enough history (week 4 on, three or more games this season and last), mean
miss:

| Forecast | Mean miss |
|---|---|
| ESPN's weekly projection | 4.67 |
| Weighted recent average | 4.87 |
| Season-to-date average | 4.95 |
| Last three games | 5.25 |
| Last season's average | 5.27 |
| One number for everyone at the position | 7.54 |

ESPN won in every season at every position, by most early in the season.
Recalibrating it per position, or blending it with recent form, fitted on
earlier seasons and tested on later ones, improved the starter mean miss by
0.03 points or less and gained no lineup points. A player's past over- or
underperformance barely predicts his next error, and the small effect runs the
other way: using it removed 0.001 points.

**Derived, from a published comparison.** Fantasy Football Analytics compares
weekly sources for 2023 to 2025, under non-PPR scoring and for the top players
at each position only. Recomputed against ESPN's stored, unrounded projection,
ESPN ranks last of nine at RB and WR and sixth at TE, and its QB rank cannot be
pinned down. It trails a simple average of the sources by about 4 to 5%, 0.20 to
0.27 points per player-week. No documented change to how ESPN builds its
projections was found for 2018 to 2025.

## 5. The season-long view and D/ST streaming

**Derived.** As a weekly forecast, ESPN's preseason projection spread over the
schedule missed by 4.93 where the weekly projection missed by 4.56, on the same
35,567 player-weeks.

**Derived.** Where the two views disagreed about which of two players would
score more in a week, 2018 to 2025 without 2023, whose stored preseason
projection was overwritten (matrix §11.10), the weekly pick won:

| Position | Pairs | Weekly pick won | Mean margin |
|---|---|---|---|
| QB | 9,134 | 54.5% | 1.31 |
| RB | 41,790 | 61.8% | 2.77 |
| WR | 44,651 | 56.7% | 1.79 |
| TE | 8,442 | 56.6% | 1.43 |
| K | 11,605 | 53.1% | 0.40 |
| D/ST | 17,893 | 58.5% | 1.86 |

For D/ST, by the gap between the two weekly projections:

| Weekly gap | Pairs | Weekly pick won | 95% range |
|---|---|---|---|
| 0 to 0.5 | 3,621 | 51.0% | 49.1 to 53.0% |
| 0.5 to 1 | 3,417 | 54.3% | 52.3 to 56.3% |
| 1 to 1.5 | 2,879 | 56.1% | 53.7 to 58.6% |
| 1.5 to 2 | 2,448 | 59.0% | 56.0 to 61.7% |
| 2 to 3 | 3,264 | 64.3% | 61.3 to 67.3% |
| 3 to 4 | 1,509 | 69.4% | 65.9 to 72.8% |
| 4 to 6 | 706 | 74.7% | 69.3 to 79.5% |

Each point a defence's weekly projection stood above its usual level turned
into about 1.16 actual points. Holding a top-four QB or TE came out even with
streaming the position. A kept defence beating higher-projected streamers three
weeks running happens about one time in ten.

## 6. Appearances with no statistic

**Derived.** 4,155 projected player-weeks are appearances with no statistic,
mostly depth players projected around 1.5 points; 38 are starters, so the
starter figures do not turn on how they are counted. The ten highest-projected
were researched game by game from box scores, snap counts and contemporary
reports. All ten took the field:

| Player | Game | Projected | Snaps | What happened | Knowable before kickoff |
|---|---|---|---|---|---|
| Josh Allen, QB | 2025 week 18, NYJ at BUF | 22.5 | 1 of 75 | Opening handoff only, to keep his starts streak alive; rested a sore foot for the playoffs | Yes, reported by the AP six days before |
| CeeDee Lamb, WR | 2025 week 3, DAL at CHI | 20.0 | 7 | Hurt on a first-quarter carry | No |
| Tee Higgins, WR | 2022 week 5, CIN at BAL | 16.5 | 10 of 63 | Aggravated a week 4 ankle sprain; no targets before leaving in the second quarter | Partly: listed questionable |
| Tank Dell, WR | 2023 week 13, DEN at HOU | 16.2 | 9 | Broke his fibula blocking on a first-quarter touchdown run | No: questionable, for an unrelated calf injury |
| Mike Evans, WR | 2019 week 5, TB at NO | 16.0 | 55 of 57 | Healthy; no catches on three targets while shadowed | No |
| Justin Jackson, RB | 2020 week 9, LV at LAC | 15.3 | 3 | Knee injury in the first quarter | Partly: knee on the report, full practices |
| Sammy Watkins, WR | 2019 week 5, IND at KC | 15.1 | 2 | Hamstring aggravated early | Partly: listed questionable |
| Adam Thielen, WR | 2019 week 9, MIN at KC | 14.5 | 7 | Re-aggravated his hamstring in the first quarter | Partly: questionable, game-time decision |
| Tee Higgins, WR | 2022 week 14, CLE at CIN | 14.5 | 1 of 67 | Hamstring flared up in warmups; played one snap | Partly: limited practice, no designation |
| Quentin Johnston, WR | 2025 week 8, MIN at LAC | 13.5 | 38 of 73 | Healthy; never targeted as the Chargers ran with a big lead | No |

No contract incentive was found behind Allen's appearance. ESPN's stored
projection shows no discount for any of these: four of the seven early injuries
were players listed questionable, and the projection is the one for a full
game.

## 7. Smaller measurements

**Derived.** At equal projections between 8 and 16, an RB delivers about 0.3
to 0.7 points less than a WR or TE.

**Derived.** In the NFL's final regular-season week, starters ran 0.75 below
projection against 0.35 in other weeks, and those projected at 15 or more 1.29
below against 0.59. The week before it shows no such effect.

**Derived.** How often a player below the starter line reaches it. Over weeks 3
to 12, a player whose projection sat below the week's 30th RB or WR, or 12th TE,
reached that line in at least one of the next four weeks:

| Below the line by | RB | WR | TE |
|---|---|---|---|
| 2 to 4 points | 31% | 12% | 10% |
| 4 to 6 points | 18% | 3.5% | 2.7% |
| 6 or more | 5% | 0.2% | 0.6% |

## 8. Win probability

**Derived, from last season's results.** ESPN's spread is about two and a half
times too wide, so its probabilities sit too close to 50%. The per-player
ceiling is not the fault: a real one-standard-deviation miss is 0.47 to 0.75
times the projection for QB, RB, WR, TE and K, close to the 0.7 the ceiling
adds. The fault is adding the ceilings up, which treats every starter on a team
as booming in the same week.

Method: ESPN's 2025 weekly projections and results for the 450 most-rostered
players, 5,370 player-weeks with a positive projection, through the read
`docs/research/espn-read-capability-matrix.md` §11.7 records. A player's
variance was modelled as a constant per position times his projection, fitted
on even weeks. On odd weeks, 20,000 matchups
between random lineups in the test league's slots, drawn from each week's
startable players, were scored both ways against the actual winner:

| Favourite's stated chance | ESPN's formula: games, favourite won | Variance-based: games, favourite won |
|---|---|---|
| 50 to 55% | 11,443, 55.3% | 4,984, 52.5% |
| 55 to 60% | 6,308, 64.7% | 4,542, 56.3% |
| 60 to 65% | 1,959, 76.7% | 3,858, 60.0% |
| 65 to 70% | 275, 84.0% | 2,819, 65.3% |
| 70 to 75% | 12, 91.7% | 1,959, 70.0% |
| 75 to 80% | none | 1,149, 77.5% |
| 80 to 85% | none | 488, 79.9% |
| 85 to 90% | none | 172, 84.3% |

The real margin wandered 30.2 points from the projected one. ESPN's spread for
the same games had a median of 77.6, the variance-based one 31.0. The
variance-based model runs two or three points overconfident in places. For the
test league's two week 3 matchups, read September 25, 2026, it gives 93.3% and
38.8% where ESPN served 75% and 46%.

Limits: lineups drawn at random rather than as managers build them, and ESPN's
ceiling taken as 1.7 times the projection throughout, since past seasons' lines
carry none.

**Derived, across five seasons.** ESPN still serves weekly projections and
results for 2021 to 2024 through the same read. Rescored with the test league's
own `scoringItems`, a rescoring that reproduced ESPN's `appliedTotal` on 128 of
128 of the league's own lines, the five seasons give 26,848 player-weeks. Fitted
season by season, the constants stayed within about 10% of one another with no
trend, and ESPN's typical miss per player was between 6.74 and 6.88 points in
every season, so its projections have not become more accurate. Pooled: QB
3.37, RB 4.23, WR 4.73, TE 4.53, K 2.79, D/ST 6.81. Fitted on four seasons and
tested on the fifth, in turn, over 40,000 simulated matchups, the stated chance
and the favourite's actual win rate agreed within half a point up to 75%, and
the model ran about two points overconfident from 75% to 90%. Variance grew in
proportion to the projection for players projected at 5 or more, and ran higher
per point below that.

**Derived, September 30, 2026: the overconfidence is not correlation.** The
constants were refitted on 2018 to 2021 and tested on 12,000 matchups from 2022
to 2025. Lineups were drawn at random each week from the top 16 QB, TE, K and
D/ST and the top 40 RB and WR by projection, with appearances counted as §1
defines them and 2023's week 1 left out. Where the model stated 73.9% the
favourite won 70.8%, three points short: closer to the 2025 test above than to
the five-season one, which agreed within half a point there. The pools differ,
and which difference accounts for that is not established. Adding a correlation
for every pair of players in the same game, fitted by position pair and by side,
moved the stated chance by 0.2 points on average and 0.7 at the 95th percentile,
and left that 70.8% at 70.9%. The favourite falls short instead: in the fifth of
matchups with a projected margin above 15 points, the result ran against the
favourite by 0.09 of the model's spread, about 2.8 points. Widening the spread
by 10% brought the 70 to 80% band level, 73.9% stated against 74.0% won, and
left the 80 to 90% band about four points high on 159 matchups.

The correlations, fitted on 2018 to 2021 errors each divided by the player's
own spread, over 38 position pairs with at least 200 instances. The largest:

| Pair | Side | Correlation |
|---|---|---|
| QB, the D/ST facing him | opponents | -0.63 |
| K, the D/ST facing him | opponents | -0.39 |
| QB, WR | same team | +0.38 |
| RB, the D/ST facing him | opponents | -0.30 |
| QB, QB | opponents | +0.28 |
| WR, the D/ST facing him | opponents | -0.27 |
| QB, TE | same team | +0.27 |
| K, D/ST | same team | +0.21 |

The rest are smaller and most are near zero; two WRs on the same team, for
instance, are uncorrelated.

**Derived, under other scoring rules.** The test league scores standard PPR.
Rescored under standard, half PPR, a 6-point passing touchdown, a TE premium,
doubled yardage, and D/ST without points-allowed tiers, the constants moved
only where the change touched: QB 4.38 with the 6-point touchdown, TE 4.91 with
the premium, D/ST 3.40 without tiers, and every skill position up by a third or
more with doubled yardage. Applying the PPR constants unchanged under each rule
set, the stated chance stayed within about two points of the result for every
set except doubled yardage, which ran about four points overconfident at 80%.

**Derived, late in a week.** The same model was tested with only a few players
left to play and the rest of the score already settled, using leads chosen to
give the leader a stated chance. With players left on both sides it stayed
within two points of the result down to one player each, from 60% to 98%. With
players left on the opponent's side only, the normal curve underrated the
leader in close positions, by five to eight points at 30 to 60%, because one
player's score is lopsided: usually under his projection, occasionally far
over. Near-safe leads were right, 95.7% stated against 95.2% held, though a
stated 98% held 96.7% with one player left. Drawing the remaining players'
outcomes from last season's results instead of the normal curve removed most of
the close-position error. **Untested:** a player whose game is in progress,
where his remaining variance is scaled by the fraction of the game left.

## 9. Limits

- One scoring system for §2 to §7, standard PPR. §8 tests other rule sets for
  win probability only.
- A handful of in-game injuries lost their stored projection, which slightly
  flatters ESPN: 1, 0, 0, 0, 3, 1, 0 and 5 for 2018 to 2025.
- The external comparison in §4 is another party's, under different scoring
  and for fewer players, and was not reproduced from its inputs.
- Simulated lineups in §3 and §8 are drawn at random rather than built as
  managers build them.
