# The Model Behind ESPN's Weekly Projections

**Research date:** December 4, 2026, from observations through December 3.
**Status:** Dated observation. Not a specification, and it authorizes no
feature. Nothing here adjusts a projection ESPN has published. §4 supersedes
`docs/research/espn-projection-movement.md` §4 as a description of how ESPN
updates after a game, and §10 supersedes the formulas of
`docs/research/espn-backup-promotion.md` §5.
**Method:** The projection recorder's 2026 log, since carried into an
installation's projection history (ADR 0114): every change to a weekly
projection, its points and its stat components, polled every five minutes from
September 27 to December 3; ESPN's stored final weekly
lines for 2018 to 2026 with every stat component, read without credentials on
December 3 as `docs/research/espn-projection-accuracy.md` §1 describes; public
play-by-play (nflverse); and ESPN's public game feed and list of official
corrections for 2026. Every number came from a script, every part was
re-derived with separate code by a second analyst, a check's correction is used
wherever it made one, and refuted claims are left out.
`tools/espn-projection-model/` regenerates recorded snapshots from the inputs
inverted out of them and re-checks a season's stored lines against the
arithmetic. Times are US Eastern.
**Scope:** What ESPN's weekly projection is made of, how it moves after games
and between seasons, and how far a predictor of ESPN's next update gets. How
far the projection misses results is in `espn-projection-accuracy.md`.

## 1. The reads and definitions

**Observed.** The log has one gap over 12 minutes after October 3, about an hour
on Saturday, October 24. A stored season holds one line per player and week,
ESPN's final projection for it (rewritable after kickoff), and no later weeks or
change times, so every step and timing below comes from the 2026 log.

- A **pass** is a run of changes to later weeks' lines, no more than ten minutes
  apart, touching 20 or more players. From each Sunday of weeks 5 to 12 to the
  Wednesday after, the log holds 73: 26 **full** passes, which rewrite every
  later week of about 430 players and 30 or more kickers and defences and come
  only Sunday to Tuesday; 36 **local** passes, availability news; and 11
  **micro** passes, noise in a few tiny rushing-rate stats.
- A **snapshot** is every line's state at one moment, rebuilt from the log: just
  before and 90 seconds after each full pass; every Sunday and Wednesday at 4 AM
  EST (5 AM EDT before November 1), the **quiet moments**; and the end of the
  log.
- An **input** is a number the lines are computed from: **typed** when it sits
  on a grid a person would type (whole or half percents, tenths, whole
  hundredths), **computed** when its long decimals follow a rule. A **unit** is
  a club with one quarterback.
- A player's **surprise** is his result minus the line his game was played
  against, the recorder's line at kickoff. A club's **update base** is its lines
  once its game has ended, just before ESPN's first full pass after it.

## 2. What the weekly projection is

**Inferred.** A top-down spreadsheet, with typed grids, polynomials pasted from
trendlines and a blank range carried between seasons (§6). **Observed:** ESPN's
in-league projections are Mike Clay's series, the 2026 preseason league numbers
matching his projection guide stat line for stat line. His ESPN column calls
them "a mixture of statistical calculations and subjective inputs" and says "on
the player level, I generate projected dropback, carry and target shares for
each player". His weekly method is unpublished.

**Derived.** For one club and one week, with h = +1 at home, -1 away and 0 at a
neutral site:

```text
TD           = a + m × (D + 0.13 h)       pass TD = s × TD, rush TD = (1 - s) × TD
plays        = P + 0.4905945 × TD
dropbacks    = (attempts + sacks) / (1 - r)       scrambles = r × dropbacks
designed     = plays - dropbacks
targets      = target share / 100 × t × attempts
carries      = carry share / 100 × designed       the quarterback adds scrambles
completions  = attempts × (c + dC)
FG attempts  = m × (f + 0.03 h)
```

a is the club's TD level, m its drive multiplier, D the opposing defence's TD
number, s the pass share of TDs, P the play base, r the scramble rate, t targets
per attempt, c the passer's completion base, dC the defence's completion number
and f the club's field-goal level. A club's TDs do not depend on the opposing
offence; the projected margin enters only through its passing volume (§5).

Receivers divide the club's completions, passing yards and passing TDs in
proportion to targets × a raw rate: the catch base plus dC (most clubs have one
receiver, usually the fourth wide receiver, with no defence term); the yards
base plus the defence's yards number dY plus K × own targets (K: WR 1, TE
0.4649401, RB 0.6901426); the TD base plus L × the club's passing TDs (L: WR 1,
TE 0.827701367, RB 0.305820815). Nothing is clipped, so a negative TD base gives
a negative projected TD when the club's passing TDs are small. A carrier's yards
are carries × (own yards per carry + the defence's number dR), with no home
term, and the club's rushing TDs split by carries × a personal weight.

**Derived.** The rest is arithmetic on the line. 2-point tries are a club rate ×
(TDs + its D/ST's TDs), converted 0.3243 by pass and 0.1922 by rush. Fumbles are
one rate per touch, lost at 0.48 on a pass attempt or sack, 0.46 on a carry and
0.56 on a reception. Counters are floors of projected values, bonus stats
polynomials in them and first downs linear, so no distribution sits behind any
stat. Stat 210 is 1, or 0.5 if Questionable and 0.01 if Doubtful, on the coming
week only. A D/ST line is built from the opposing offence's line (its sacks and
interceptions; yards allowed = passing + rushing yards - 6.5 × sacks; points
allowed = 6 × (TDs + return TDs) + 3 × field goals + extra points + 2 × 2-point
conversions), band stats from a 31-row table picked by the defence's rank that
week, and per-play rates. No player's line is typed by hand: what is typed for
him is his shares, whether he is listed and for which weeks, and no later week
was ever edited on its own (0 of more than 61,000 later club-week states).

**Observed.** Jason Sanders' stored line for week 12 of 2026 (`statSourceId` 1,
`appliedTotal` 10.18275922), its field-goal and extra-point stats:

```json
{"74": 0.463194042, "75": 0.642279061, "76": 0.179085018, "77": 0.610842306,
 "78": 0.734033212, "79": 0.123190906, "80": 1.302732353, "81": 1.322339242,
 "82": 0.01960689, "83": 2.376768701, "84": 2.698651515, "85": 0.321882814,
 "86": 1.837105545, "87": 1.874597495, "88": 0.03749195}
```

**Derived.** Attempts from 50 yards and over (75), 40 to 49 (78) and under 40
(81) are 0.238, 0.272 and 0.490 of his 2.698651515 (84). The three make rates
(74 / 75, 77 / 78, 80 / 81) are one skill number, 0.9881726, less 0.267, 0.156
and 0.003, and the extra-point rate (86 / 87) is that number capped at 0.98.
5 × 74 + 4 × 77 + 3 × 80 + 86 - 85 = 10.182759, the `appliedTotal`. The shares
and offsets are 2026's (§6).

**Derived.** Shares are typed all season: target shares on whole percents of the
club's targets, summing to 100 in every clean club-week, and carry shares on
half percents of the designed-rush base with the quarterback's designed share
inside the 100, not renormalised when the listed shares miss 100. Club inputs
are typed until one switch, at week 5's Monday pass (October 12, 11:47 AM EDT),
when the drive multiplier (1.06 for 26 of 32 clubs), the play base (61.354059 +
0.5 j), the pass share (whole hundredths), the club TD levels (tenths) and the
field-goal level (1.911635) began to follow results. After it the club TD level
and the field-goal level each sit, club by club, in one of two regimes, typed
(one decimal) or computed by rule, chosen at the week's sitting (§4); 11 to 24
of about 32 club TD levels are typed at a time. Defence TD numbers stay typed in
whole steps, with computed writes on October 26, November 9 and November 30.

**Derived.** Per-player rates are computed throughout, and the exact rules
below, for players, clubs and defences, share one shape: the season's rate
blended with a prior by a count over a constant, capped, as the defences'
yardage numbers are by min(G, 152) / 570, G the league's games played. Where
priors are recovered they nest the same way, over earlier seasons onto typed
defaults (a 2026 rookie wide receiver's catch base starts at 0.618528).

## 3. How exactly it regenerates

**Derived.** Inverting a snapshot gives its inputs; running them through §2
regenerates every line. Constants come from every later week of the snapshot,
or, held out, from two later weeks in three with the third regenerated. Shares
and the inputs with no formula (pass attempts, sacks, interceptions, club
passing yards, return yards, stat 45, stat 210, the D/ST per-play rates) are
read from the week regenerated and not counted: over the 23 snapshots after full
passes, 58,594 constants, 93,881 typed shares and 283,937 read values against
2,511,060 values computed.

| Snapshots | Count | Values computed | Within 1e-6 or the feed's rounding |
|---|---|---|---|
| After each full pass of weeks 5 to 7 and 9 to 12 | 23 | 2,511,060 | 99.996% |
| The same, held out | 23 | 806,593 | 99.997% |
| Sunday and Wednesday quiet moments from October 4, and the end of the log | 19 | 2,102,289 | 99.996% |
| The same, held out | 19 | 694,872 | 99.996% |
| A separate check on states the model was not built on: after seven local passes and week 8's three full passes; Thursday and Friday middays, Saturday evenings and one Tuesday midday | 37 | 4,085,564 | 99.996% |
| The same, held out | 37 | 1,337,184 | 99.997% |

Held-out scores leave out the club-weeks whose TD total or carries would be
copied from the week being scored, which the analysis's held-out rows also
scored (808,051, 696,709 and 1,340,629 values, with the same misses). The first
four rows are `tools/espn-projection-model/`'s on the standalone recorder's
database; on its copy in the history's format the quiet-moment rows rebuild a
few more club-weeks, as the tool's README explains. The tool cannot select the
separate check's states, so its two rows are the analysis's, the held-out count
less the 3,445 values of those club-weeks.

Week 8, where the parts were developed, has its full passes only in the check;
the quiet-moment rows include its Sunday and Wednesday. ESPN serves some small
stats at three significant digits (37, 38, 57 and 63 always; 26, 35, 36, 43, 44
and 62 at times), so within 1e-6 alone the share is about 89.8%. Allowing for
that, every stat regenerates on 100% of held-out lines except rushing 2-point
conversions after the full passes (99.987% of 7,886 lines) and receiving TDs at
the quiet moments (99.988% of 17,248 lines); points from unrounded values
differ from ESPN's, scored from the served stats, by at most 0.00016; and the
check's only other misses were five receiving TDs, 1e-6 to 6e-6 off. Set aside:
club-weeks failing the identities (63 of 6,610, after setting aside 406 stale
lines and 22 current lines of one receiver that his passer's totals leave out),
mostly a line from an earlier generation of inputs or a player filed under no
club. Only sums are identified for c and dC, a yards base and dY, yards per
carry and dR, and a + m × D, so their absolute scale is a convention. The TD
form held on every snapshot from September 29 to December 3, and §2's formulas
did not change over the log; only game edits (§4) leave the TD form.

## 4. How ESPN updates after a game

**Derived.** What moves after games is the inputs, in six kinds of step:

| Step | What moves | For whom | When |
|---|---|---|---|
| A. Shares | typed target and carry shares; fumble rate; drive multiplier and play base; a computed club TD level; the field-goal level; the first part of the pass share | the club that played | the first full pass starting after its game ends (224 of 230 club-games) |
| B. Rates | targets per attempt, scramble rate, completion base; catch and yards bases; yards per carry; the second part of the pass share | the club that played, players with the opportunity | the first rate pass at or after step A: the same pass in 134 club-games, a later one in 88 |
| C. League re-rating | the defences' three yardage numbers; every receiver's TD base; every carrier's TD weight; every kicker's skill; every club's 2-point try rate | everyone, played or not | every rate pass |
| D. Typed TD pass | defence TD numbers in whole steps; typed club TD and field-goal levels | clubs and defences chosen by hand, idle ones included | the Monday pass, merged into Monday morning in weeks 7 and 10; Tuesday for the Monday game |
| E. League scale | the scale and offset of the defence TD numbers | every defence | from November 9, every pass that takes games in |
| F. Hand edits | one game's TDs, dropback share and kicker attempts before kickoff; availability (listings, withdrawn lines, stat 210) | one game or one player | any time, mostly local passes |

- Share-only full passes run step A alone: the Sunday mid-afternoon full passes
  (weeks 5, 6, 9 and 12), the Sunday-night pass of weeks 5, 8 and 11, and one
  Tuesday pass of week 8. Week 9's and week 12's Monday passes ran only steps D
  and E.
- The **sitting**, the pass where typed club values are reviewed, is usually the
  Monday pass. It reviews every typed club, including clubs on a bye or in the
  middle of a game. The Tuesday pass that takes in the Monday-night game reviews
  those two clubs again: in each of weeks 5 to 13 it retyped, untyped or newly
  typed one of their levels, in eight it moved one or both of the defences they
  faced off the common rescaling, and it typed no other club's level afresh and
  moved no other defence.

**Observed.** First changes of the main passes. P1 is the first pass touching
200 or more players at least six hours after Sunday's main kickoff, P2 the next
touching 100 or more:

| Week | P1 | P2 |
|---|---|---|
| 5 | Sun Oct 11, 11:06 PM EDT | Mon Oct 12, 11:47 AM EDT |
| 6 | Sun Oct 18, 10:00 PM EDT | Mon Oct 19, 1:32 PM EDT |
| 7 | Mon Oct 26, 9:35 AM EDT | Mon Oct 26, 1:21 PM EDT |
| 8 | Sun Nov 1, 10:58 PM EST | Mon Nov 2, 12:10 PM EST |
| 9 | Mon Nov 9, 9:40 AM EST | Mon Nov 9, 1:02 PM EST |
| 10 | Mon Nov 16, 8:21 AM EST | Mon Nov 16, 1:19 PM EST |
| 11 | Sun Nov 22, 11:12 PM EST | Mon Nov 23, 9:52 AM EST |
| 12 | Mon Nov 30, 8:29 AM EST | Mon Nov 30, 2:07 PM EST |

**Derived.** A game enters at the first full pass that starts after it ends,
never before, and nothing takes a Thursday game in before Sunday; in weeks 5,
6, 9 and 12 a Sunday mid-afternoon full pass took in Thursday and morning games.
In weeks 5, 6, 8 and 11 P1 started 13 to 106 minutes before the Sunday-night
game's last play, so P2 was the first full pass after every Sunday game (in
weeks 5, 8 and 11 P1 moved shares only); in weeks 7, 9, 10 and 12 P1 came nine
to ten hours after it and moved rates as well as shares. The Monday game is
taken in on Tuesday. Nothing changed between midnight and 6 AM in two months,
and every Sunday a burst lands 16 to 50 minutes before the early kickoffs. Lines
for a game a club has still to play are not rewritten by the Sunday and Monday
passes, so a Monday-night club reaches kickoff without the weekend's re-rating,
about 0.1 TD off, every week.

**Derived.** Dated changes of method:

| When | Change |
|---|---|
| October 1 to 2 | the fumble rate's position defaults re-set |
| October 12, 11:47 AM EDT | club inputs switch from typed preseason values to results (§2); step A's volume part begins; the league's typed 2-point try rate, 0.087731, gives way to the rule |
| October 15, 4:46 PM EDT | every club's receiving rates re-split among its receivers with club totals fixed, about 3,400 lines; the first negative receiving TD appears |
| October 18, 9:55 AM EDT | 18 of 20 rookie wide receivers leave two shared default TD bases at once, before any week-6 game ends |
| October 26 | 21 defence TD numbers computed once, leaving the tenths grid |
| November 9 | the defence TD numbers take a league scale and offset |
| November 23, 10:27 AM EST | the computed dC and dY, own and opponent terms alike, are multiplied by exactly 7/8, which cannot be told from their 152-game cap becoming 133 |

**Derived.** In points, a week's steps move a player's later weeks by 0.082 to
0.118 of his own surprise per later week, by one pass or two, with no drift from
week 5 to week 12: the response `espn-projection-movement.md` §4 and
`espn-read-capability-matrix.md` §11.15 measured. It is what the input steps add
up to, not a rate ESPN applies.

**Derived.** A club's TD level is one cell for every week while its passer is
listed week by week, so a backup's level typed for one game drags every
remaining week until names or levels catch up: New England for 120 hours from
November 16, and Miami's weeks 14 to 18, 0.292 TD lower from November 10 and
never restored.

**Derived, the cause Inferred.** Five games were edited for that game alone,
typed per club and written once: Washington at the Giants in week 10; Kansas
City at Buffalo, New Orleans at Cincinnati, Las Vegas at Cleveland and Seattle
at San Francisco in week 12. The first four measured cut kicker attempts 9% to
29% and TDs 5% to 11%. On November 1, 17 minutes before kickoff, about 0.1 TD
was typed off the club TD levels of the six clubs in that day's three Florida
games, and that night's pass put it back (Tampa Bay's on Monday at midday).
Edits track the forecast chance of rain (AUC 0.95 to 0.98 from four days out),
none came for wind alone, and no kicker was cut for a game in 2024 or 2025:
weather is the likely reason.

**Observed, January 1, 2027.** A club can carry two full starting passers for a
while, when ESPN changes who starts and has not yet cleared the other's line. On
January 1 at 12:39 PM EST the Jets' Geno Smith, Questionable, got 29.4 attempts
back beside Cade Klubnik's 28.3, and both lines still stood six hours later. In
nine such club-weeks of 2026 the receivers' catches, yards, and touchdowns matched
exactly one of the two passers. In the eight since settled, that was the one the
club kept: the other's line was cleared, or he had changed clubs.

## 5. Every input, and how much of it is recovered

**Derived**, every row, on the 2026 log, as the analysis left them on
December 4. Of 35 inputs, 13 are **exact** (a rule reproduces the input to the
inversion's noise wherever it applies), 11 **partly exact** (one part exact, the
rest a labelled unknown), 4 **correlated** (a rule tracks it, none reproduces
it), 6 **fitted** (only a fitted stand-in, mostly for values typed by hand) and
1 **open**. Steps are §4's.

| Input | Step | Status | Rule, or what is known |
|---|---|---|---|
| Fumble rate per touch | A | exact | min(0.02, a tiered blend of fumbles per touch since 2022 with playoffs, this season's, and a position default): 1,822 of 2,091 values within 1e-6; the rest are 53 players whose touches differ from public counts by 1 to 6 |
| Drive multiplier m | A | exact | the club's drives per game, mean weighted 1 to n with the latest heaviest, over 10, on the sheet's drive table, which holds four club-games one drive short of public counts: 662 of 662 states after full passes, 404 of 404 at the quiet moments |
| Club TD level a, computed | A | exact | 10 m × the same weighted mean of TDs per drive: 1,584 of 1,584 and 1,644 of 1,644 |
| Field-goal level, computed | A | exact | f = 10 × the weighted mean of attempts per drive: 168 of 168 computed values; 63 returns to the rule, all within 2e-5 |
| Kicker skill | C | exact | 40 q = (40 - n) L + his n kicks' values + H, L the league's mean kick value and H a personal constant, 23.3364865 for a first-year kicker plus terms in his 2025 and 2024 kicks: 2,152 of 2,152 at 40 attempts or fewer |
| Catch base, quarterback part | B | exact | every receiver moves K × the completion base's change, K 0.2836318 (WR), 0.2074387 (TE), 0.0869517 (RB): 96.2% within 3e-6 |
| Catch base, running back's own step | B | exact | (receptions - prior × targets) / 63 below 50 season targets, then 50/63 of the change of his season catch rate: 74.9% of next games within 3e-6 |
| Yards per carry, wide receivers | B | exact | 0.0225 × (yards - prior × carries): 63.6% of next changes within 2e-6 |
| 2-point try rate | C | exact | league rate × (1 - β) + β × the club's tries per TD, β = min(0.7, G / 285): 74,512 of 74,512 club-week values; the cap has not bound yet |
| Defence TD number, carried forward | D, E | exact | (D + Y) × mbar / mbar' - Y', mbar the league's mean drives per game over 10 and Y ten times its TDs allowed per drive: 247 of 352 defence-passes, every miss a write |
| Scale and offset of the defence TD numbers | E | exact | 1 / scale = mbar: 45 of 45 and 23 of 23 snapshots |
| Play probability, stat 210 | F | exact | 1, 0.5 if Questionable, 0.01 if Doubtful, coming week only |
| Scramble rate, computed | B | exact | (1 - w) × prior + w × his season rate, w = min(dropbacks, 360) / 400: 273 of 298 states |
| Targets per attempt | B | partly exact | attempts and dropbacks are public play-by-play less plays snapped directly to another player, plus trick passes on plays he snapped (198 of 198 passer-games); the target count is off public counts by one or two in 45 of 198 games |
| Completion base | B | partly exact | the same dropback rule: 129 of 183 starter steps, up to one constant per snapshot |
| Catch base, TE and WR own step | B | partly exact | a depth rule below 50 targets (K 64.19622 TE, 65.93271 WR; 0.00092008 and 0.00111996 receptions per air yard): exact in 72 of 310 TE and 68 of 422 WR games |
| Yards base, quarterback part | B | partly exact | every receiver moves by one club number in ratios 1 : 0.5110 : 0.3247 (WR, TE, RB), idle receivers within 1e-6 at every full pass; the yards scale is not pinned |
| Receiving TD base | C | partly exact | one league number per pass × each receiver's loading, 96.1% within 1e-6; the number is exact per pass but nothing forecasts it, and at a club's own game one club factor rescales its untargeted receivers |
| Defence yards per carry, dR | C | partly exact | league weight min(G, 152) and opponent term exact, idle steps 311 of 311; the defence's own term misses played steps (0 of 200) |
| Defence completions, dC | C | partly exact | opponent term exact; the whole number scaled by 7/8 from November 23 (211 of 211 pairs); own coefficient fitted |
| Defence yards per target, dY | C | partly exact | opponent coefficient exact; the whole number scaled by 7/8 from November 23; own coefficient fitted, outside both clean candidates |
| Yards per carry, quarterbacks | B | partly exact | 0.012 × (yards - prior × carries), pinned in games whose carries are all scrambles or kneels (7 readings, 5 passers); the remainder is rms 0.061, 36% of no change |
| Pass attempts, sacks, interceptions, club passing yards | with the margin | partly exact | dropback share = unit base - 0.00371594 M - 0.0000180870 M², M the projected margin from the two D/ST lines: 3,290 of 4,183 club-weeks within 1e-6; the unit base's step carries 78.5% of the share's squared post-game change and is unidentified; sack share, interceptions and yards per attempt within 2e-3 to 7e-3 relative |
| Rushing TD weight | C | partly exact | its own league number per pass, to about 1e-4; each carrier's loading read to 1% to 6% |
| Play base P | A | correlated | B + 0.25 × the weighted mean of plays plus TDs, moving only at the club's own game: input miss 0.064 against 0.375 for no change; 0.25 fitted in sample |
| Yards base, own step | B | correlated | a linear step in yards and targets captures 18% (WR), 30% (TE) and 73% (RB) of the held-out variance; 44%, 59% and 82% with receptions in place of targets |
| Game edits before kickoff | F | correlated | whether one comes tracks the forecast chance of rain; the sizes are typed per club |
| Pass share of TDs | A, B | correlated | a count-weighted blend, n / (n + 3) over the club's n games, of a club prior and its season pass-TD share: input miss 0.0183 against 0.0316 for no change |
| Target shares | A | fitted | typed whole percents, stepped about a fifth of the way toward the game's share (0.193 over nine seasons); a concave step with inverse settlement of freed share gets 38.8% of rows exact with the listing given |
| Carry shares | A | fitted | typed half percents; a step of 0.3 of the gap, then 0.25, chosen on earlier weeks |
| Club TD level, typed | D | fitted | old + 0.125 × the TD surprise, worth 0.017 points a skill row; nothing visible predicts how many clubs get typed |
| Field-goal level, typed | D | fitted | whether a club is typed follows its distance from 1.911635; the value is a blend of the rule, 1.911635 and the old value, to one decimal |
| Yards per carry, running backs | B | fitted | identical games step differently, so no constant fits; stand-in 0.00213 per yard |
| Defence TD number, typed steps and computed writes | D | fitted | round(0.08 × the TDs-allowed surprise, 1): mean miss 0.087 TD against 0.114 for no step; the 41 computed writes of November 9 and 30 fit no form |
| D/ST per-play rates | per week | open | tackles per opposing play sit at the defence's most common value in 6,346 of 6,547 defence-weeks; the steps are not modelled |

## 6. Nine stored seasons

**Derived**, running the 2026 arithmetic unchanged on each season's stored
lines. One stored week per club cannot separate an input from its opponent's
term or show anything inside a week, so only identities within a line, a
club-week or two quiet weeks are tested.

**Held since 2018 or 2019:** whole-percent target shares over the listed
receivers, half-percent carry shares with the passer's designed share inside the
100, receivers summing to the passer, every floor counter, the bonus polynomials
of stats 15, 17 and 56, the ratios 0.6535, 0.7, 3/97, 119/881 and 33/967, the
lost-fumble shares, 0.65 fumbles recovered per forced fumble, 6.5 yards per
sack, and the D/ST's sacks and interceptions taken from the opposing passer, as
exactly as in 2026.

| Season | Rebuilt |
|---|---|
| 2019 | stat 210 and the tackle stats appear; 2018's hand-typed receiver lines (about 20 a week, one-decimal targets and receptions) end |
| 2020 | fumble TDs per fumble 0.0044, after 0.00393; the 31-row band table |
| 2022 | one passer line per club, after two; no band table, which returns in 2023 |
| 2023 | first downs and field-goal yards; one fumble rate per touch for every kind; Washington's weeks 17 and 18 lose their 2-point stats and stay blank through 2026, which reads as one file carried forward (**Inferred**) |
| 2024 | plays = club base + slope × TD, slope 1.4356172; 2-point shares 0.3243 by pass and 0.1922 by rush |
| 2025 | slope 1.2492029; the 2-point base takes the week's own D/ST TDs from week 2 |
| 2026 | slope 0.4905945; four-decimal club TD totals built on tenths; the drive-weighted multiplier |

The receiver TD term L is absent from 2020's preseason generation, and negative
receiving TDs, which it produces, first appear in 2022 and 2023, so it entered
in one of 2021 to 2023 (**Inferred**).

**Changed between seasons:** the kicker constants below, the plays-per-TD slope
with the play base's grid step (0.65593 in 2024, 0.70557 in 2025, 0.5 in 2026),
and the 2-point split (rush over pass 0.385185 in 2018 and 2019, 0.398551 in
2020 and 2021, 0.479486 in 2023, 0.592661 from 2024). Every kicker line sits on
its season's distance shares, and its make rates on one skill number less the
season's offsets:

| Season | 50 and over | 40 to 49 | Under 40 | 40 to 49 rate less 50 and over | Under 40 rate less 40 to 49 | Extra-point rate less 40 to 49 |
|---|---|---|---|---|---|---|
| 2018 | 0.1514 | 0.3035 | 0.5451 | 0.1590 | 0.1420 | 0.1470 |
| 2019 | 0.1529 | 0.3051 | 0.5420 | 0.1497 | 0.1540 | 0.1561 |
| 2020, 2021 | 0.1530 | 0.3170 | 0.5300 | 0.1175 | 0.1833 | 0.1835 |
| 2022 | 0.1670 | 0.3140 | 0.5190 | 0.1380 | 0.1860 | 0.1700 |
| 2023 | 0.1880 | 0.3000 | 0.5120 | 0.1340 | 0.1530 | 0.1400 |
| 2024 | 0.2020 | 0.2810 | 0.5170 | 0.1130 | 0.1630 | 0.1440 |
| 2025 | 0.2150 | 0.2780 | 0.5070 | 0.1010 | 0.1690 | 0.1630 |
| 2026 | 0.2380 | 0.2720 | 0.4900 | 0.1110 | 0.1530 | 0.1560 |

Next season's values cannot be read off earlier ones.

**No fixed switch week.** Club-level inputs turn from typed to computed in one
step a season, after the games of week 3 (2023), week 4 (2022, 2024, 2025),
week 5 (2020, 2026) or week 6 (2019); per-player rates move from the first week
in every season but 2020. The 2026 club TD form is not visible before 2026
(four-decimal totals in 11 of 3,821 clean club-weeks of 2018 to 2025, against
135 of 135 in 2026 weeks 1 to 5), though one stored week per club cannot tell a
new form from long-decimal inputs.

## 7. Stat corrections

**Derived**, from the log against ESPN's public list of official corrections
(974 stat changes in weeks 1 to 12, 814 of them defensive credits), its game
feed and public play-by-play.

- The sheet takes an official correction to a box-score stat at the first pass
  that rewrites that input after the correction is written: Bijan Robinson's
  week-7 fumble, written Thursday, October 29 at 12:54 PM EDT, entered his
  fumble rate at the Sunday-night pass of November 1 (10:58 PM EST, 83.1 hours
  later), and every write of his lines in between kept the old value.
- Fumbles, kicks and rushing totals follow the official record: lateral rushing
  yards count, and Reichard's missed 71-yard fair-catch free kick (week 11) was
  in his skill number 64 hours before ESPN's own lines added it, so the kicking
  data do not come from ESPN's fantasy lines.
- Official target corrections were not taken in any case tested, two through
  passers' target counts and three through receivers' catch bases.
- None of the unexplained moves is a correction. Philadelphia's week-7 rushing
  yards sat one above every public copy from October 27 to November 3 with no
  official change behind them, and three single-defence steps (the Chargers on
  October 26, Miami on November 3, Pittsburgh on November 9) never reverse.
- Timing explains 1 of 47 games where the sheet's target count differs from
  public play-by-play, and 1 of 53 players whose fumble rate does. A correction
  is worth a few hundredths of a point at most; Robinson's fumble moved his line
  0.027.

**Inferred.** The passing counts behave like a charting feed (its own target
definition, plays snapped to another player left out, no target corrections),
while fumbles, kicks and rushing totals follow the official record.

## 8. The rule the predictors were built under

Every number in the arithmetic is one of three kinds, and each is chosen its
own way (#627):

1. **Exact rules**, ESPN's formula and its numbers reproducing its recorded
   values to about a millionth, are kept whatever they score. A points
   comparison only checks the wiring: an exact rule scoring meaningfully worse
   exposes an error elsewhere.
2. **ESPN's formula with a fitted number**, where the shape is ESPN's and the
   data does not pin the number down, is fitted on all the data that holds it,
   2026 and the stored seasons alike, never pooled across a dated change of
   method. It is rounded only where ESPN's own constants in the same role are
   round: its caps and simple multipliers usually are (0.7, 0.98, 40, 7/8), and
   its levels and starting values usually are not (61.354059, 1.911635,
   64.19622). A case that could be this kind or the next is treated as this
   kind unless a rough version beats it beyond noise on held-out weeks.
3. **Rough approximations**, for values typed at ESPN's weekly reviews and for
   calculations not yet cracked, are whatever predicts ESPN best on weeks held
   out of their fit, judged on the post-game figure first and the kickoff
   figure second, and where points tie, on how close the input itself comes.
   They ship as fitted, and take a round value only where it predicts better.

Where part of an input is exact and part not, the exact part is used and the
remainder is a labelled approximation, never a fitted constant that silently
absorbs it. Nothing is fitted to one league's behaviour. A constant fitted on
2026 alone stands where 2026's log is the only data that separates it, as it
is for every step that needs a before and an after. A difference within noise
is a tie: beyond noise means more than about two standard errors from zero,
keeping its sign under both of §9's trims. Stopping the search on an input
means it no longer pays this season, not that it is closed.

**Derived.** So the quarterbacks' yards-per-carry step runs on the exact 0.012,
which ties the fitted 0.01244 (step rms 0.0611 against 0.0614), and a residual
on designed runs and kneels stays off, having raised the miss to 0.0662; and
§10's backup versions replace fitted regressions wherever they tie or beat them
held out.

## 9. Predicting ESPN's update before it lands

**Derived.** update5f, the season's last predictor of ESPN's update, inverts a
club's update base into inputs (§3), applies each step ESPN has still to run by
the rules of §5, and projects the coming week through the arithmetic. Exact
rules run where they exist; the rest are labelled stand-ins chosen on earlier
weeks only, such as the carry step (0.3 in weeks 5 and 6, then 0.25) and the
typed field-goal regime's coefficients. Still chosen on the scored weeks: the
0.08 typed defence step, the pass-share blend's constant, the play-base slope
0.25, the typed TD step 0.125 and which passes are sittings; ten numbers fitted
on every 2026 week, the defence TD step 0.1, the own-term steps of dC 0.1 and
dR 0.125, and seven stand-ins for the opponent and club terms and running
backs' yards per carry; and the constants earlier versions chose on these
weeks' points, carried forward. dY's opponent coefficient is an exact read, and
so are the dated facts: the November 23 scaling, Buffalo's and Tennessee's
typed completion numbers, a one-off partial intake for the 2-point try rate at
week 8's Sunday-night pass, when Robinson's correction entered, and Chicago's
week-12 drive count.

Post-game scores the coming week's lines once the week's steps have landed,
weeks 5 to 12; to kickoff scores them at the club's next kickoff, weeks 5 to 11.
Rows are players who played, availability cells aside. The comparators: no
change, ESPN's line at the update base; the current rates, the per-stat shares
of `espn-read-capability-matrix.md` §11.15; and the first predictor built on the
model, on December 4, with eleven numbers fitted on these same weeks and ten of
the current rates. Mean absolute miss per row, in points:

| Scored | Rows | No change | Current rates | First predictor | update5f |
|---|---|---|---|---|---|
| Skill players, post-game | 1,912 | 0.868 | 0.699 | 0.640 | 0.627 |
| Kickers, post-game | 223 | 0.649 | 0.649 | 0.647 | 0.359 |
| D/ST, post-game | 219 | 0.396 | 0.396 | 0.330 | 0.307 |
| Skill players, to kickoff | 1,552 | 1.122 | 0.960 | 0.891 | 0.855 |
| Kickers, to kickoff | 190 | 0.694 | 0.694 | 0.699 | 0.419 |
| D/ST, to kickoff | 190 | 0.477 | 0.477 | 0.408 | 0.385 |

update5f's paired differences, standard errors clustered by club-week. T1 drops
the largest 1% of errors and the two weeks of largest summed difference, T2 the
club-weeks carrying the largest 5% of the difference:

| Scored | Against no change | Against the current rates | Against the first predictor |
|---|---|---|---|
| Skill, post-game | -0.241 (se 0.017; T1 -0.221, T2 -0.214) | -0.072 (se 0.012; T1 -0.053, T2 -0.056), 8 of 8 weeks | -0.013 (se 0.007; T1 -0.015, T2 -0.008), a tie |
| Skill, to kickoff | -0.266 (T1 -0.244, T2 -0.234) | -0.105 (T1 -0.077, T2 -0.088) | -0.036 (se 0.008; T1 -0.026, T2 -0.025), 7 of 7 weeks |
| Kickers, post-game | T1 -0.20, T2 -0.22 | the same | -0.288 (se 0.033; T1 -0.197, T2 -0.215) |
| D/ST, post-game | T1 -0.060, T2 -0.067 | the same | -0.023 (T1 -0.013, T2 -0.014) |

Dropping the two weeks of ESPN's largest moves leaves -0.007 against the first
predictor post-game and -0.031 to kickoff: only the kickoff margin over it holds
under every trim. The typed field-goal regime cuts the kicker miss of the same
predictor without it from 0.463 to 0.359 post-game (T1 -0.065, T2 -0.061), and
by 0.126 to kickoff.

**Derived.** The availability layer: before kickoff, every player the next
game's final injury report lists Out or Doubtful, quarterbacks included, gets a
line of exactly 0, and nothing moves onto teammates. Over weeks 5 to 11 ESPN's
kickoff line was 0 for 125 of the 126 such rows. On every skill row (2,437,
players who did not play included) the layer gains -0.406 (se 0.045; T1 -0.267,
T2 -0.307; 7 of 7 weeks), the largest single gain found, and update5f with it
beats the first predictor to kickoff by -0.437 (se 0.046; T1 -0.303, T2
-0.336). Settling the reported players' shares onto teammates instead costs
+0.047 on each unreported row. In all 11 club-weeks with a zeroed starting
quarterback the replacement stays at 0 against ESPN kickoff lines of 8.8 to
17.6, 0.065 points a skill row; filling his row with §10's first-week estimate
recovers 87.9% of it, and rescaling his receivers through the replacement's
club totals is untested.

**Derived.** The post-game skill miss, about 0.63, has not moved in seven rounds
of formula search: the exact rules tie in points, and the forward carry step,
the play base and the typed field-goal regime are what earn them.

**Derived, December 8.** Every choice above holds out by week. Re-chosen without
the scored week, the set beats the current rates by 0.074 per skill row
post-game (T1 0.055, 8 of 8 weeks) and by 0.102 to kickoff (T1 0.073, 7 of 7).
Under §8 the typed defence step ships at its fit, 0.0834; the pass-share blend
gives way to the stored seasons' count update, which ties it; the sitting list
gives way to a rule a live predictor can apply, that every club taking in a
game is reviewed that week, which differs from the list only for Dallas and
Green Bay in week 6; the defence TD step and dC's own term ship at 0.1, which
predicted better than either fit held out; and every other fit ships as fitted.
That set ties update5f on every scored set.

**Derived, December 8.** The estimate the projections tool ships (ADR 0119) is
that set without its kicker rules, which come separately, and without the depth
term in the receivers' catch-base step, with every input read from ESPN and the
forward carry step at 0.3, near the stored seasons' slope of 0.31. Held out by
week it misses by 0.628 post-game and 0.853 to kickoff for skill players and by
0.314 post-game for D/ST, a tie with the set. Started from every pass between a
game and its settled line, and running only the steps the history shows still
to come, it beats no change by 0.055 per skill row once step A has landed (se
0.015, 5 of 5 weeks), where running every step again would cost 0.30.

**Derived, December 8.** The reading of the history counts a club taken in
after the week's review as reviewed by the pass that takes it in, as the
Monday-night game's clubs are on Tuesday (§4). The scores above start no later
than that pass, so they never reach this state.

**Derived, December 8.** The kicker rules ship with ADR 0121: the field-goal
level, the typed field-goal regime with the value blending the rule, 1.911635
and the old level 0.5, 0.3 and 0.2 and its coefficients fitted on every recorded
week (-2.633, 0.484 and 5.444 on a constant, typed before and the rule's
distance from 1.911635), and kicker skill with the window held at 40 past 40 own
tries. Each try's distance and result come from ESPN's play text, which matches
the public play-by-play in all 324 kicker-weeks of weeks 1 to 12. Most full
passes re-rate kicker skill, not only step C's rate passes (week 8's
Sunday-night pass moved it and no defence), so the reading of the history finds
its last re-rating on its own: eight or more kickers' skill moving by more than
1e-6 marks every pass of weeks 5 to 13 that moved it. From every club group's
update base in weeks 6 to 12, with update5f's earlier-week coefficients, the
engine's kicker skill and field-goal level agree with update5f's within 3e-14;
attempts differ only where the drive multiplier does. The Sunday zero-attempt
entry needs no rule in a live estimate, which reads that state from the history
once the pass has run. Held out by week through the shipped gate, each week's
coefficients from earlier weeks, kickers miss by 0.365 post-game against 0.649
for no change (T1 -0.193, 7 of 8 weeks) and by 0.424 to kickoff against 0.694
(T1 -0.175, 6 of 7); D/ST, whose points allowed include the opposing kicker's,
by 0.306 post-game against 0.311 without the kicker rules.

**Observed, December 15.** The reading of the history took the clubs' typed
levels as reviewed only once a pass was seen typing one afresh, which the review
does not always do, so in a week whose review typed none every club read as
still owing it until the next week's games. Over one installation's history from
week 4 to week 14, one full pass a week moved 13 to 29 defences off the common
rescaling, and no other full pass moved more than five. That pass typed a club
level afresh in weeks 5, 7, 10, 11, and 13; in weeks 6, 8, and 12 only earlier
passes did, on the Friday or the Sunday, and only week 6's included a full pass;
in weeks 4, 9, and 14 no pass did. In no week did a level change after it for a
club the changing pass did not take in. The review therefore shows in the
defences, and the reading now takes the clubs' levels as reviewed at the pass
that moves them, as well as at an earlier full pass seen typing one afresh, so
that a level typed before the review is not expected again. Week 14's review
came with Monday night's game on Tuesday, December 15, at 9:39 AM EST.

**Derived, December 16.** Three later weeks do not pin the TD form down. The
history's lines two days after each of weeks 5 to 13, inverted from weeks 16 to
18 alone (no byes), gave multipliers from -4.04e+06 to 3.64e+06 at 7 of 9
moments, each still reproducing every line; weeks 15 to 18 alone matched every
later week to 1e-8 at all 9. With fewer than four later weeks the reading of
the history therefore reads each pass from the lines of the first one or two of
them: a re-rating where carriers' yards per carry move against 8 or more
defences, a kicker re-rating where 8 or more kickers' make
rate from 40 to 49 yards moves, and the review where the difference between an
idle club's two later weeks moves off the common rescaling for at least 3 and
30% of the idle clubs listing one passer in both, or, from one week, where 12 or
more idle clubs' touchdowns move off the common change. So few weeks cannot show
a review merged into the pass that takes in most of the week's games, so the
typed steps also land at the first full pass after a week's Monday-night game,
by which every step had landed in weeks 5 to 12. Replayed over weeks 5 to 12
with the season cut three, two, and one weeks after each played week, against
the reading from every later week at 202 moments, a club's projections read
stale or fresh alike at 3,020 of 3,020 club-moments with three or two later
weeks and 2,708 with one, never fresh early; the 312 others stay stale until
that pass.

**Derived, December 16.** The coming projections with fewer than four later
weeks carry ESPN's TD inputs from the last read of four, just before the first
game of the fourth week from the end is over. At each full pass since, the
rules above step each computed multiplier and club TD level for the games the
pass takes in, and carry the defence numbers by the map that holds the most of
them exactly, the league's drives rescaling among those tried. What the rules
leave, levels and multipliers typed afresh, defence writes, game edits, and
each linked group's floating constant, is solved from the remaining weeks'
lines as the reading the rules and the typed grids explain best. The other
inputs are read from those lines with the TD inputs fixed, each additive fit's
floating constants pinned where the read before had them, and a unit seen in
one week given its receivers' yards bases from that read. The reading of each
pass also takes a level typed afresh where an idle club's touchdowns move by
whole tenths off the common change, which the estimate needs: a re-typing at an
earlier pass otherwise stays pending and is applied twice. Replayed through
the coming projections over weeks 5 to 12 at the same 202 moments, against the
reading from every later week over the first two weeks after the played one,
the estimate missed by 0.0013 points for skill players, 0.0009 for kickers, and
0.0004 for D/STs with three later weeks; 0.0045, 0.0012, and 0.0011 with two;
and 0.011 for each with one; no change missed by 0.12, 0.13, and 0.07. Against
ESPN's settled lines for players whose game was over, it missed 0.254, 0.156,
and 0.176 with two later weeks, against 0.324, 0.300, and 0.211 for no change.
With three later weeks every line a full read gives had an estimate, and with
two all but 0.3%. With one, 26 moments had no read to carry from, the history
beginning after their anchor, and at the others 6.6% of the lines had none: a
unit seen in that one week takes its receivers' yards bases from the read
before, which a club whose passer changed since, or whose lines were not clean
at the link before, does not have. Club freshness agreed as before.

**Derived, December 17.** The history's reading holds a club's week to one
passer, receivers summing to him in catches, yards, and touchdowns, one kicker,
and the facing D/ST's yards allowed, and a week that fails, even with a stale
line or two set aside, is read for nobody. Read once an hour through each update
window of played weeks 5 to 14, 2.9% of the next two weeks' club-weeks were set
aside at a time, 70 in all: 48% of those hours for no kicker line or two, 33% for
receivers' catches 1% to 11% short of the passer's completions, 12% for
receivers' touchdowns off the passer's by at most 0.03%, all in weeks 13 and 14,
and 7% for no passer line or two. The touchdown cases are ESPN rewriting some of
a club's lines between full passes and not the rest: at 3:31 PM on December 13,
during the Lions' week-14 game, it rewrote four receivers' week-15 lines and not
the passer's, leaving their touchdowns 0.000047 apart until its 9:15 PM pass. A
week with no single kicker line that no repair reads is now read for everyone but
its kicker, the share of scores followed by a 2-point try taken from the passer's
2-point conversions (stat 19 is 0.3243 × tries) in place of the kicker's
extra-point tries, which leaves 1.5% set aside. Replayed every six hours over the
same weeks against ESPN's settled lines, the lines this reads rebuild ESPN's own
where nothing is owed, and the estimates read before moved by at most 0.0001
points for skill players and 0.09 for D/STs. For the stale
skill players it newly reads, the estimate missed by 0.98 points against 0.88 for
the stale line over all 274 of their lines, but where a line then moved a point
or more it pointed the right way 81% of the time and missed by 1.51 against
1.89. Read the same way, the touchdown cases' estimates tracked nothing ESPN then
did (correlation 0.06), so those weeks stay set aside.

## 10. The backup promotion rebuilt on the model

**Method.** `espn-backup-promotion.md` estimates, with fitted points
regressions, ESPN's figure for the player it promotes when a starter is out.
That estimate was rebuilt in the model's terms on events from the stored lines
of 2018 to 2026, by that record's definitions (first events of 2018 to 2025: RB
265, as before; WR 227 against its 237; TE 229 against 230; QB 202 against 199).
Stand-ins were fitted on 2018 to 2022, one season out when choosing, and tested
on 2023 to 2025 and 2026 weeks 1 to 12. Better and worse mean that the 95%
bootstrap interval of the paired difference in absolute miss excludes zero;
anything else is a tie. H and B are, as there, the starter's and the named
club-mate's figures for the club's last game before the absence.

**Derived.** Given the event week's actual tables, the arithmetic reproduces
ESPN's promoted figure to a median 0.12 (RB), 0.11 (WR) and 0.05 (TE) points,
so what is left is the share ESPN gives him, which carries 91% to 100% of the
squared miss. ESPN keeps the promoted player's own per-touch inputs; the
touchdown pull of 0.43 in that record's §3 is the club's fixed rushing TDs
spread over fewer weighted carries (0.436); and a skill-player ruling moves no
club input (the passer line is unchanged in 73 of 96 rulings, and 16 of the
other 23 meet a change on the opponent's line in the same poll), while a
quarterback ruling moves the passer line and often lowers the club's TD total.

| Case | Old estimate | Rebuilt on the model | Held out, median miss | Verdict |
|---|---|---|---|---|
| RB, first week | 5.31 + 0.293 H + 0.482 B | his shares from lin4 | 2023 to 2026: 0.93 against 1.27 for the old form refit (87 events) | better by the mean (-0.364); a tie in each period alone |
| WR, first week | 2.59 + 0.203 H + 0.650 B | his shares from lin3 | 0.83 against 0.95 (101) | better by the mean (-0.243); a tie by the median |
| TE, first week | 2.65 + 0.189 H + 0.613 B | his shares from lin4 | 0.71 against 0.89 (83) | a tie; better by the mean on 2023 to 2025 |
| QB, first week | 10.48 + 0.227 H | 11 labelled stand-ins | 2023 to 2025: 1.14 against 1.33; 2026: 1.03 against 1.22 | a tie in every period |
| RB, WR, TE, later weeks | his promoted figure plus the usage move | ESPN's promoted tables moved once by update5f, then one share step | 2026: 0.70 against 1.10 for the figure and 0.89 for the refit usage move (59 events) | better than the figure and the published usage move; ties the refit |
| QB, later weeks | his promoted figure | the figure plus 0.0662 × his per-touch surprise | 2023 to 2025: 1.10 against 1.24 | better on 2023 to 2025 (-0.121); a tie on 2026 |

The first-week shares come from stand-ins fitted by least absolute deviation in
share space, sT and sX the starter's and the named player's reference-week
shares and gX his share of the reference game's targets or non-passer carries:
RB (lin4) targets 2.5342 + 0.2338 sT + 0.5594 sX + 0.1411 gX and carries
8.9874 + 0.4390 sT + 0.5917 sX + 0.1289 gX; WR (lin3) targets 6.2051 +
0.1966 sT + 0.5556 sX; TE (lin4) targets 3.6664 + 0.2119 sT + 0.3802 sX +
0.2676 gX. His per-touch inputs stay at the reference week's, the part of the
starter's share he does not take enters the club sums at the share-weighted
reference rates of the position's other listed players, and the club's rushing
TDs follow the change in the opposing D/ST's points allowed at 6.95 points a
TD. Ranges, 10th to 90th percentile of ESPN minus the estimate, one season out
on 2018 to 2022: RB -2.62 to +2.04, TE -1.02 to +1.14. Later weeks put ESPN's
own promoted tables into the coming week, apply update5f's club and rate update
once, and step the shares 0.2 of the way toward the game's for targets and 0.4
for carries.

- **The RB edge needs the event week's club inputs**, as ESPN shows them after
  its weekly update and before the ruling; with the reference week's every
  position only ties (RB 1.25 against 1.27).
- **TE's stand-in was chosen after a result was seen**: the rule that picks lin4
  was settled once the pre-registered form had lost to the old formula by the
  mean on 2026's 11 TE events.
- **QB is a tie.** Inside the fitting window, with forms re-chosen per fold, the
  old formula is better on first promotions (+0.137); the held-out lean needs
  the promoted quarterback's own history; and the 2026 form's TD stand-in
  shrinks a club total that already carries the exact opponent term.
- **Later weeks.** Where ESPN still projects the absent starter for the coming
  week, the old tool's own case (20 events in 2026), RB beats all three old
  methods (0.65 against 1.55, 1.28 and 1.45), WR ties (worse on the point
  estimate, every interval holding zero) and TE ties. Adding the usage move to
  the model is worse wherever measurable (+0.215 to +0.401). Where ESPN already
  shows the promoted line (39 events), the model version only ties update5f run
  on ESPN's own state (-0.247, interval -0.926 to +0.296).
- **Other scorings** need no refit of the model versions: on standard scoring,
  2023 to 2026, lin4 gives RB 0.81, WR 0.52 and TE 0.45 against 1.17, 0.79 and
  0.59 for the old formulas refit, each better.

**Unchanged** from `espn-backup-promotion.md`: who ESPN promotes (its §6; the
number two was promoted in 77.7% of RB, 74.4% of WR and 74.2% of TE first
events, against its 79%, 75% and 76%), the Tuesday signals (§6), return weeks
and absence lengths (§7), the chance the starter sits (§9), and the 2026 Jets
check (§8), reproduced to the cent. **Corrected** there: "at QB neither input
moves it" (§5) fails on 2023 to 2025; "a league scored differently needs a
refit" (§9) no longer applies to the model versions; and its 24 repeats among
72 RB events are not reproduced.

**Derived, December 6.** Refit with each season left out in turn on every stored
season through 2026's week 12, the forms re-chosen inside each fold by the same
rules, the model versions beat the old formulas refit the same way by the mean
at RB first week (1.45 against 1.70) and later weeks (1.16 against 1.30), by
both measures at WR and TE first week and at TE later weeks, and by the median
at WR later weeks (0.64 against 0.84), and tie them at QB in both cases. No 2026
cell stands apart from the other seasons. The RB, WR and TE forms hold (lin4,
lin3, lin4; the later-week step 0.2 and 0.4). At QB, interceptions take the
own-history form, the designed share a flat 6%, the median of ESPN's typed ones,
and the later-week residual rises to 0.0847. Across the nine folds one stand-in
changes form, in one fold, where leaving 2022 out of 2018 to 2022 changed four
of the eleven. Reading ESPN's post-game update from its coming-week lines,
instead of predicting it with update5f, ties on the old tool's 20 events of 2026
(-0.002, interval -0.173 to +0.161), as does rerunning the first-week rebuild at
week k (-0.043). In 2 of the 20 ESPN ruled the starter out in the same pass as
the update, so only the state before it was ever readable.

## 11. Limits, and what stays open

- One season's log: the update is scored on 2026 weeks 5 to 12, and some
  constants were chosen on them (§9). Stored seasons hold no timing and cannot
  separate an input from its opponent's term.
- The arithmetic regenerates lines from inputs; it does not forecast the typed
  ones. Share edits, which clubs a sitting retypes, typed defence steps and game
  edits are judgement, predicted only by fitted tendencies.
- Points are the PPR template's; the model's components rescore for any league.

**Not recovered** (§5): the dropback share's unit base, 78.5% of its squared
post-game change and 95.8% of that off any typed grid, with the sack share,
interceptions and yards per attempt; the TD side's league numbers, exact per
pass and not forecastable, and the factor rescaling a club's untargeted
receivers at its own game; the defences' own terms, the yards scale, running
back yards per carry and the quarterbacks' remainder; the sheet's sources for
scrambles, targets, air yards and four drive counts; the preseason field-goal
level 1.911635; stat 45 and return yards; the D/ST per-play rates; and §7's
three single-defence steps.

**Untested, read forward from week 13 (#617):**

| Test | Read | What it would show |
|---|---|---|
| Kicker skill past 40 own attempts | the first kicker line past 40, expected in weeks 14 to 16 | the cap form, 40 q = 40 L + (40 / n) × the sum of his own (v - L) + H, within 1e-6 makes the window exact; within about 0.005, the form is right and an offset or the pool is off; another form fitting replaces it |
| 2-point try-rate cap | the first full pass after league games pass 199.5, in week 14 | 0.7 reproducing all 32 clubs within 1e-6 confirms the cap; G / 285 fitting means there is none |
| §9's shipped estimate held out | every choice locked at week 12 | the kickoff margin over the first predictor carrying over confirms it; single post-game weeks say nothing |
| Availability with quarterbacks | final reports from `tools/injury-report-recorder/` | ESPN's kickoff line at 0 for each reported Out or Doubtful player keeps the row-level drop; one well above 0 is a counterexample |
| Typed defence step 0.08 | weeks 13 and 14 | beating both no step and the unrounded step keeps it; losing to either drops it |
| A computed defence write after those of November 9 and 30 | week 15's matching pass, if one comes | rms near 0.092 for 0.093 + 0.408 T + 0.534 × the weighted TDs allowed per game keeps that blend as the description |
| Alternation in how many field-goal levels a sitting retypes | weeks 13 and 14, pre-registered | each week's residual opposite in sign to the week before's retyped share keeps it a candidate; the same side retires it |
| Single-play sources | weeks 13 and 14, from the game-feed recorder | the sheet's air yards matching an early feed version shows it reads data before revisions, and a receiverless throw charted toward a back explains his one-target offset; versions agreeing where the sheet differs end the search |
| Correction timing | every correction from week 12 on, from `tools/stat-correction-recorder/` | the corrected value entering at the first pass that rewrites the input confirms §7's rule for that stat; a target correction entering is a counterexample |
| Backup, first week | new first promotions and quarterback rulings | lin4 tying or beating 2.65 + 0.189 H + 0.613 B keeps it at TE; the QB form that passes the club's whole change through, which ships, tying or beating 10.48 + 0.227 H keeps it |
| Backup, the old tool's later-week case | new events, pooled with 2026's 20 | the per-position comparison of §10 on more events |

**The 2027 re-check (#616).** The constants of §6 can change before any season,
so 2027's can be read only from its own first lines. The 2026
log saw the season-start switch and its typed preseason values only from week 4
on; a log running from 2027's preseason would show them directly. The
stand-ins of §10 were refit on 2018 to 2026's week 12; once 2026 is complete
they are refit with it, each season left out in turn. The rows above that
read single plays and correction timing depend on
the game-feed recorder's versions of every game from week 13 and the
stat-correction recorder's timed changes from December 2.
