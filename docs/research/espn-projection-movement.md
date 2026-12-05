# How ESPN Projections Move, and What Predicts a Breakout

**Research date:** October 3, 2026.
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Nothing here adjusts ESPN's projection. As a description of how ESPN
updates after a game, §4 is superseded by
`docs/research/espn-projection-model.md` §4.
**Method:** The September 29, 2026 reads of seasons 2018 to 2025 that
`docs/research/espn-projection-accuracy.md` §1 describes, ESPN's athlete records
for the players in them, and the September 29 read of 2026, which holds every
remaining week's projection. Eight analyses ran independently on shared tables,
and each analysis's headlines were re-derived from scratch by a separate check;
where the two differ, the check's figure is used. A final pass reconciled the
analyses and added the comparisons in §5's second table, §6 and §7, which were
not independently re-derived.

**Scope:** How much ESPN's weekly projection moves through a season, how the
top of the board turns over, how ESPN updates after a game, and whether
anything known at the time predicts that a player below starter level will
become a starter. The question behind it is which bench players to hold for
upside. How far a weekly projection misses, and how it compares with other
forecasts, is in `espn-projection-accuracy.md`.

## 1. The reads and definitions

**Observed.** Player birth dates, draft rounds and experience come from ESPN's
athlete records, read once per player on October 3, 2026, without credentials,
for the 1,590 QBs, RBs, WRs and TEs projected at 1 point or more, or with an
appearance, in 2018 to 2026:

```http
GET /v2/sports/football/leagues/nfl/athletes/{playerId}?lang=en&region=us
Host: sports.core.api.espn.com
```

The id is the fantasy player id. An undrafted player's record carries no
draft. Jalen Coker's, with the fields not used left out:

```json
{"id": "4695883", "fullName": "Jalen Coker", "dateOfBirth": "2001-10-30T08:00Z",
 "age": 24, "experience": {"years": 3}, "draft": null}
```

**Observed.** In 2019 the average draft position ESPN still serves is 0 for
all 1,113 players; in 2020 Saquon Barkley's is 165.9; Puka Nacua's 2023 draft
rank is 16. **Inferred:** a completed season's draft rank and average draft
position are not the preseason values, and neither is used. The preseason
projection is: a completed season's season record holds it
(`espn-read-capability-matrix.md` §11.10), except for 2023, which was
overwritten, and 2018, whose game count is games played, so its per-game rate
is taken as the total over 16 games.

**Definitions.**

- **League.** 8 teams, full PPR, starting QB, 2 RB, 2 WR, TE, FLEX (RB, WR or
  TE), K and D/ST, with 7 bench slots. K and D/ST are left out.
- **Starter line.** Each week, the projection of the last starter at the
  position when the 8 teams fill those slots by ESPN's projection. On average
  QB 18.7, RB and WR 13.5 (the FLEX line), TE 10.3; the 48 RB, WR and TE
  starters split about 19.4 RB, 20.6 WR and 8 TE.
- **Decision point.** Named by the week it precedes: "before week 5" means
  weeks 1 to 4 are played. A player's view there is his projection for his next
  game; what he does next is measured over the following 4 weeks and over the
  rest of the season through week 17. 41,759 player decision points, before
  weeks 1 to 14, have a projection above zero.
- **Points per projected week.** Points over the weeks ESPN projected him to
  play, counting a week without an appearance as zero. Points per appearance
  overstates depth players, whose quiet weeks often record no statistic.
- **Becoming a starter.** A starter-level average over the rest of the season
  (points per projected week at or above the line); or weeks ESPN projected him
  at or above the line, which are the weeks a lineup that follows projections
  would start him; or, in §3, finishing in the top N at his position by points
  per projected week, N being his position's starter count.
- **At equal projection.** Compared within the same position, a 1-point band of
  the next-game projection, and the same decision point or a band of them, so a
  group is never credited for simply being projected higher. §4 holds the
  projection before the surprise instead.
- **Drift and persistence.** An effect measured against the next-game
  projection splits into ESPN later moving its own projection (drift) and the
  player beating those later projections (persistence).

## 2. How much projections move

**Derived.** Of the 2,063 player-seasons that started the season projected at
3 points or more:

| | Before week 4 | Before week 8 | Before week 12 |
|---|---|---|---|
| Not projected (out or dropped from the depth chart), of all | 13% | 19% | 22% |
| More than 20% from the season-start projection, of those projected | 30% | 46% | 49% |
| More than 50% from it, of those projected | 9% | 15% | 17% |

The projection here is the mean of the last three weekly projections, so one
matchup does not count as a move. Rises slightly outnumber falls among players
still projected. Depth players move most: before week 8, 81% of the top tier
of QBs and 57% of the top tier of RBs sit within 20% of where they started,
against 22% of third-tier RBs.

**Derived.** A matchup moves a stable starter's weekly projection about 5% a
week (QB 6.0%, RB 6.1%, WR 4.9%, TE 5.1%); the opponent alone explains about
3% of a weekly change. The size of weekly changes is flat from week 2 to week 17,
a mean absolute log change of 0.19 to 0.23 in every week. Net movement away
from the preseason view still levels off by midseason, because moves driven by
news reverse: the mean absolute log distance from the season-start projection
is 0.20 at week 3, 0.45 at week 7 and 0.54 at week 17.

## 3. How the top of the board turns over

**Derived.** Of ESPN's preseason starter set (QB 8, RB 19, WR 21, TE 8; 448
player-seasons), 77% are still in ESPN's top N at week 4 and 61% [55.6, 65.3]
at week 8, and about the same at week 12. Nearly all of the change happens in
weeks 1 to 6, and about 20% of the set is out in any midseason week. 62% finish
the season in the top N by points per projected week, 54% by total points.

**Derived.** Of the players who were top-N producers over weeks 5 to 17:

| ESPN's view before week 5 | Share | A season |
|---|---|---|
| Already a starter | 58% | 29 to 36 |
| Next N by projection (the bench range of an 8-team league) | 23% | 11 to 16 |
| Ranks 2N+1 to 3N | 6% | 2 to 7 |
| Deeper | 3% | 1 to 3 |
| Out | 10% | 4 to 8 |

**Derived.** A healthy player in the bench range before week 5 becomes a
rest-of-season starter 23.2% [19.4, 27.2] of the time: RB 22%, WR 26%, QB 20%,
TE 22%. ESPN's order within the range matters. Over decisions before weeks 4 to
11:

| RB rank | 20 to 25 | 26 to 31 | 32 to 38 | 39 to 57 |
|---|---|---|---|---|
| Becomes a starter | 34.9% | 20.6% | 13.2% | 5.0% |

| WR rank | 22 to 27 | 28 to 35 | 36 to 42 | 43 to 63 |
|---|---|---|---|---|
| Becomes a starter | 36.7% | 20.5% | 14.1% | 6.5% |

The gradient is shallower early in the season: top third against bottom third
is +16 points before weeks 4 to 7 and +26 to +27 before weeks 8 to 11.

**Derived.** When a bench-range player breaks out, ESPN projects him at
starter level for at least one game a median 2 weeks later (1 for RBs); on the
mean of three weekly projections, 85% are promoted, a median 3 weeks later. A
lineup that starts by projection gets about 57% of his starter-level weeks. An
injured drafted starter is not a better hold than a healthy bench player once
the weeks he misses count: 16% against 24% finish top N by total points.

## 4. How ESPN updates after a game

**Derived.** ESPN moves a player's next weekly projection by 0.120 points
[0.115, 0.126] for each point he beat or missed his projection by, over 34,890
games, in every season (0.107 to 0.131). The move comes at once and stays: the
total change 1 to 4 games later is 0.120, 0.127, 0.127, 0.119, and earlier
games add about 0.01. On the decision points where both can be measured, ESPN
moves 0.124 and his later scoring justifies 0.111; at equal next-game
projection the gap is +0.001 [-0.007, +0.009], so ESPN neither under- nor
overreacts on average. Whether it underrates rookies is not established either
way. The rate varies:

| | Points per point of surprise |
|---|---|
| No earlier game this season | 0.156 |
| 1 earlier game | 0.143 |
| 8 or more | 0.095 |
| Projected under 5 | 0.201 |
| Projected 15 or more | 0.086 |
| RB, QB, WR, TE | 0.137, 0.126, 0.113, 0.106 |
| Rookies | 0.145 |

**Derived.** The rate differs by what the surprise was made of. Per point of
surprise from extra targets and carries, ESPN moves 0.224 against 0.160
justified; from yards per opportunity and catch rate, 0.080 against 0.125; from
touchdowns, 0.064 against 0.057. At equal next-game projection it overrates a
volume surprise by about a fifth and underrates an efficiency surprise. Both
signs hold in all eight seasons; together they improve a rest-of-season
forecast by 0.3%.

**Derived.** The last game's points explain 13% of the variance of ESPN's next
change, 17% with its parts, and the opponent about 3% more. The rest is not
identified, and is mostly news: injuries, depth charts, a clubmate out. A
rise not explained by the player's own games reverses: each point of such a
rise over three weeks is followed by 0.30 points a week below the raised
projection, in all eight seasons, about 80% of it ESPN lowering the projection
again.

**Observed.** In the one weekend of 2026 a copy of the projection recorder
covers, ESPN changed next week's projection for 428 of 439 players between 6 PM
and 11:30 PM EDT on Sunday, September 27, the night of that week's Sunday
games. Those changes moved 0.08 points per point of the game's surprise
(correlation 0.47).

## 5. What predicts beating the projection, at equal projection

**Derived, no effect.** Measured on the chance of becoming a starter and on the
points above the line, not only on the average:

| Signal | Effect | 95% range |
|---|---|---|
| Beating the projection so far this season (per SD) | -0.09 points a week | -0.19 to 0.00 |
| Same, added to a forecast and tested on other seasons | better in 2 of 8 seasons | |
| Hot start, beating it by 2+ a game over 2+ games | -2.4 starter-level points | -5.0 to +0.3 |
| Big week 1 (beat by 10+), below the line, against on-track players at the same updated projection | 14.5% against 18.3% starter-level | -14 to +7 |
| Week-to-week volatility | -1.1 starter-level points | -5.4 to +3.4 |
| Improving trend in points (per SD) | -0.7 starter-level points | -2.5 to +1.0 |
| Rising target or carry share | slightly negative; zero once ESPN's own projection history is held | |
| A big week 1, on weeks projected as a starter | 2.0 against 1.8 weeks; points above the line in them -1.0 against +1.2 | -5.0 to +0.8 on the points |

"Starter-level points" are percentage points of the chance of a starter-level
rest-of-season average. The volatility result rules out an edge above about 3
to 4 points. Of the rest-of-season spread at equal projection, about 40% is
week-to-week noise and 60% a change in the player's level; neither part
differs with past volatility.

**Derived, effects that hold.** Below the starter line:

| Signal | Starter-level rest of season | Persists against ESPN's later projections | Caveats |
|---|---|---|---|
| RB in his first two seasons, drafted in round 1 or 2, against RBs in their third season or later | 47.4% against 10.3% (+37 [23, 54]) | +2.0 points a week | 35 player-seasons, and the round split was found after the fact. Young RBs drafted later: +2.0 [-2.1, +5.9] |
| In ESPN's preseason starter set, against the next preseason tier | +16.8 [8.4, 26.0] | +0.57 a week | Both halves of the data; -10 in 2025 |
| RB second on his club behind an RB projected under 15, against other RBs | +5.6 [2.0, 9.4] | +0.39 a week | Not significant within either half alone. Behind an RB projected 15 or more, -8.2 against lead backs |

Pooled youth measures are weaker because they mix these with late-round and
undrafted players: rookies of every kind, against players in their fourth
season or later, +6.8 [2.0, 11.7]. A record of several
seasons below starter level carries no penalty that could be detected beyond
age and draft round, though the test could not rule out about 7 points.

**Derived, effects against the next-game projection only.** A player whose
next-game projection is propped up by the absence of a clubmate projected 6 or
more becomes a starter 14.9 points less often [-20.7, -8.7]. A next-game
projection away from the player's own season average moves back toward it:
per point of gap, +0.24 a week [0.18, 0.30] where it sits below and +0.43
where it sits above. About 80% of each is ESPN's later projections moving. §6
shows ESPN's rest-of-season figure already holds most of that.

## 6. Against ESPN's rest-of-season figure

**Derived.** The September 29, 2026 read holds every remaining week's
projection, and their sum is the season record (§11.10 of the read matrix). It
has 15 starter-quality players projected out for some weeks and back later,
with 37 clubmates at their position. The 25 still projected after the return
were projected a median 1.71 times higher while the starter is out; the other
12 drop to zero. Mack Hollins: 9.40 in weeks 4 to 7, 4.86 after A.J. Brown's
return. Braelon Allen: 12.78 in week 4, 6.39 after Breece Hall's. A fill-in
here is a clubmate of a starter projected 10 or more; in §5, 6 or more.

**Derived.** Fitted on that read before week 4, the rest-of-season figure
already carries most of the drift in §5: all of the fill-in drop, about 70% of
the return toward a player's earlier level, and about 73% of the later rise of
ESPN's week 1 starter set, the stand-in for the preseason set in 2026. What it
leaves, in points a week, for players projected 3 or more:

| Effect | Against the next-game projection | Left against the rest-of-season figure |
|---|---|---|
| Fill-in for an absent clubmate | -2.11 | -0.16 [-1.44, +1.12] |
| Recent rise in projection | -1.47 | -0.65 [-1.27, -0.02] |
| Week 1 starter set | +1.73 | +1.02 [+0.34, +1.70] |
| Young round 1 or 2 pick, below the line | +2.27 | about +1.6 |

This rests on one season at one decision point.

## 7. Choosing bench holds

**Derived.** Below the line, before weeks 3 to 11, each point of next-game
projection raises the chance of a starter-level rest of season by 5.1 (RB), 5.9
(WR), 5.3 (TE) and 6.1 (QB) percentage points, from about 8% at 6 points below
to 34 to 42% at less than 1 point below. On the reading of 3 or more later weeks
projected as a starter it is 7 to 9 points. A single week is different: there,
the higher of two players projected within a point outscores the other only
52% of the time (`espn-projection-accuracy.md` §3). Over a rest of season the
gap compounds.

**Derived.** Ranking each week's below-the-line pool (RB and WR ranks 21 to 60,
TE 9 to 20, QB 9 to 16, before weeks 3 to 11) by next-game projection gives an
RB pick 2.24 and a WR pick 2.52 later weeks projected as a starter. A score
built from the intuitive signals in §5 (volatility, trend, age, volume
surprise, past over-performance, backup RB), fitted on other seasons, changes
that by 0.00 [-0.15, +0.15] per RB pick and +0.003 per WR pick. Adding two
flags, an RB in his first two seasons of any draft round and ESPN's preseason
starter set, to the RB and WR pool changes 20% of the top 10 picks and raises a
pick's chance of a starter-level rest of season by 2.6 points [0.5, 4.6] from a
base of 29.6%, in 7 of 8 held-out seasons; against a stand-in for the
rest-of-season figure, by 1.6 [0.2, 3.0]. A hold that becomes a starter is
worth about 16 points above the line over the rest of the season for an RB and
8 for a WR, in the weeks a projection-led lineup starts him; a miss is worth
about nothing.

## 8. Limits

- ESPN's past rest-of-season figures were not stored, so §5 is measured
  against the next-game projection and §6 rests on one 2026 read.
- No league rosters: whether a player was available, and whether holding him
  beat claiming him once his projection rose, is not measured.
- Several effects are smaller in recent seasons: the preseason starter set in
  2025, older RBs (a large shortfall in 2018 to 2021, none detectable in 2022 to
  2025), undrafted players after 2022.
- The young round 1 or 2 RB effect rests on 35 player-seasons.
- QB and TE tests cannot rule out effects of 6 to 28 points.
- 2023 has no preseason projection and no week 1 projection.
