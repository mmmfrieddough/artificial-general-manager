# Recorded observations

**Recorded:** August 15, 2026 ·
**Extended:** September 1, September 6, September 30, October 2, October 12, October 14, October 16, October 18, October 20, November 1, November 23, November 24, December 2, December 6, December 15, December 16, and December 18, 2026 ·
**Applicability:** 2026 NFL season

How the handbook's claims were reached. O-01 to O-06 describe the published
corpus and how much weight a passage in it deserves. O-07 onward record what a
read-only pass over live ESPN state established, and what it could not. The
maintainer skill (issue #82) needs both.

Nothing here is a mechanic. Mechanics live in the modules, and a value read
from one league stays here rather than reaching one.

---

## O-01 — Football articles carry cross-sport boilerplate

**Related claims:** `COND-C14`, `LMGR-C23`

Several articles inside ESPN's Fantasy Football category contain text that is
plainly not about football:

| Source | The intrusion |
| --- | --- |
| SRC-HC-115003845711 | Fair Play section H names "ESPN Fantasy Baseball League Manager leagues" |
| SRC-HC-4407164936980 | Position-limit worked example is a baseball 1B/3B player |
| SRC-HC-360000036711 | The same baseball example, repeated |
| SRC-HC-115003850391 | The same baseball example again, in a trades article |
| SRC-HC-47191636761492 | Quotes a notification subject line naming Fantasy Baseball |
| SRC-HC-360000037931 | Salary-cap example names baseball players |
| SRC-HC-360000137872 | Draft-strategy examples are baseball, flagged as applying to all sports |

**Why it matters.** The surrounding rule is usually still correct — ESPN shares
one fantasy platform across sports — but a passage written for another sport is
weaker evidence for a football-specific detail, and a football-specific
exception could be missing from it entirely. Claims resting on these passages
are cited normally but should be first in line for empirical confirmation.

---

## O-02 — A substantial part of the corpus is years old

Articles are presented uniformly as current; only the API exposes an edit date.
**Every** source that backs a claim and was last edited before 2026. Ten of
the ninety-six, as re-read on September 6, 2026:

| Last edited | Source | Subject |
| --- | --- | --- |
| 2020-08-18 | SRC-HC-115003938712 | Lineup Lock Times |
| 2020-08-18 | SRC-HC-115003939052 | Roster Dumping |
| 2020-08-20 | SRC-HC-115003903131 | Fair Play/Conduct (Multiple Teams) |
| 2020-08-20 | SRC-HC-115003915372 | Impeding Other Team Managers |
| 2020-08-20 | SRC-HC-360000139352 | Salary Cap Draft Auto-Offers |
| 2020-08-20 | SRC-HC-360000140911 | Online Draft Player Queue |
| 2021-07-26 | SRC-HC-360012409372 | Fantasy Football Glossary and Terms |
| 2021-08-05 | SRC-HC-115003927611 | League Types |
| 2025-02-21 | SRC-HC-115003939192 | Roster Slots (Defense) |
| 2025-12-11 | SRC-HC-115003883612 | Playoff Scoring |

**Why it matters.** Lineup lock behavior and the D/ST slot catalog are
load-bearing and rest on text five or more years old. Work this list top-down
under RM-01, the seasonal handbook audit, which is issue #351.

**Three rows left it on September 6, 2026, and the reason differs.** Roster
Settings and Scoring & Stat Corrections were republished on August 18 with
their text intact, so the claims resting on them are unchanged and merely
better dated. The D/ST fumble article was retired outright, its text folded
into the D/ST Scoring article, and `SCOR-C13` now cites that one.

It is complete rather than illustrative on purpose: a partial list read as a
priority order sends a maintainer to a 2025 source while a 2020 one under a
live scoring claim goes unvisited.

It is also a query over `publisher_edited` in `sources.yaml` frozen into prose,
so it is only true until a source is added or re-verified. Nothing keeps it
true automatically; a revalidation re-runs the query and rewrites the table,
which is what the September 6 pass did.

---

## O-03 — The corpus is reachable through a supported API

**Retrieval used by this session.** ESPN's support site runs on Zendesk, whose
public Help Center API serves article bodies and metadata as JSON:

```
https://support.espn.com/api/v2/help_center/en-us/categories/360000094171/articles.json?per_page=100&page=N
```

Category `360000094171` is Fantasy Football. On August 15, 2026 it held 144
articles across 8 sections, and the paginated listing returned every body in
two requests — no per-article fetching, and no page scraping.

Three properties make this the right retrieval path for the maintainer skill:

- **Article ids are stable** and are already this handbook's source ids, so a
  revalidation can fetch exactly what a claim cites.
- **`edited_at` is exposed**, which the rendered page does not show. It is the
  only way to detect that a source changed under a claim.
- It is a documented interface rather than HTML parsing, so it does not break
  when the site is restyled.

Direct fetches of the rendered `support.espn.com/hc/...` pages returned HTTP
403 during this session; the API returned 200 for the same articles.

---

## O-04 — Veto thresholds are stated in ten-team terms

**Related claims:** `TRAD-C06`, `COND-C07`

Three articles state the veto threshold as "4 out of 10", "at least 4 team
managers", or "four of the ten team managers", alongside the general rule of
50% of teams not involved in the trade. In a ten-team league those agree:
eight uninvolved teams, half of which is four.

The absolute numbers are therefore a worked instance of the percentage rule,
not a separate rule — but they read as fixed, and a league of another size will
not match them.

---

## O-05 — Several articles carry no mechanics at all

`SRC-HC-360049308631` (Acquisition and Waiver Settings) is a single "click
here" link. `SRC-HC-360048828552` (Trade Review setup) has an empty body.
`SRC-HC-360048828792` (IR Settings) is one sentence about LMs adding IR slots.
`SRC-HC-115003845751` (Fantasy Football 101) and `SRC-HC-360012409372`
(Glossary and Terms) are a welcome paragraph and an off-site link respectively.
`SRC-HC-360052266492` and `SRC-HC-360052715971` are video descriptions.

They are recorded in `sources.yaml` with a `limitations` note so that a future
session does not spend time re-opening them expecting content, and so that
their titles are not mistaken for coverage.

---

## O-06 — The Fantasy Football category is broader than football

Of the 144 articles, 39 became no source; `corpus.yaml` lists every one of
them under a stated reason. Most concern account recovery, app connectivity,
league chat, team logos, and the 2026 NFL Fantasy migration — the product's
support surface rather than what the platform enforces. The migration articles
are the borderline group: current and football-specific, but describing a
one-time data import rather than a season mechanic.

**Two articles in the category are not about football at all**, and both are
cited as sources precisely so the exclusion of their content is on the record.
`SRC-HC-47193513759636` and
`SRC-HC-47191913665940` document playoff seeding for H2H Each Category and H2H
Most Categories leagues. They sit in the Fantasy Football category, and both
are substantial and current, so a keyword search for "playoff seeding
tiebreakers" reaches them before it reaches the football article.

The football article states the boundary explicitly: it "applies to H2H Points
leagues with playoff settings, and all ESPN Fantasy Football leagues (which use
the H2H Points format)". That single sentence is the strongest available guard
against importing another sport's rules, and it is why `SCHD-C26` exists as a
positive claim rather than as an absence.

The category is not a reliable filter for sport. Neither is the section. Only
an article's own applicability line is.

`corpus.yaml` records the disposition of all 144 articles — cited, or excluded
with a reason — so that this triage is auditable rather than asserted.

---

## O-07: ESPN's own defaults are readable, and no league can spend them

**Related claims:** `SCHD-C04`, `SCHD-C16`, `SCOR-C17`, `TRAD-C26`,
`FOUND-C13` · **Source:** SRC-OBS-DEFAULTS-20260901

`leaguedefaults/{formatId}`, read under the same views as a league, returns a
complete settings object for a named format. It belongs to no league, so
nothing has ever configured it and no history can have moved it. Six format ids
resolve, and `docs/research/espn-read-capability-matrix.md` §4.6 holds the
instrument and the ids that do not:

| `formatId` | Format | `size` | `scoringType` | `playoffSeedingRule` | `matchupPeriodCount` | `playoffTeamCount` | `revisionHours` | `vetoVotesRequired` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | FFL Standard Scoring | 10 | `H2H_POINTS` | `TOTAL_POINTS_SCORED` | 14 | 4 | 24 | 4 |
| 3 | FFL PPR Scoring | 10 | `H2H_POINTS` | `TOTAL_POINTS_SCORED` | 14 | 4 | 24 | 4 |
| 5 | FFL All Play PPR Scoring | 10 | `WEEKLY_ALL_PLAY_POINTS` | `H2H_RECORD` | 13 | 0 | 24 | 4 |
| 6 | FFL Knockout | 18 | `WEEKLY_ALL_PLAY_POINTS` | `H2H_RECORD` | 17 | 0 | 24 | 4 |
| 7 | FFL Gridiron Gauntlet PPR Scoring | 10 | `H2H_POINTS` | `TOTAL_POINTS_SCORED` | 14 | 4 | 24 | 4 |
| 8 | FFL Half PPR Scoring | 10 | `H2H_POINTS` | `TOTAL_POINTS_SCORED` | 14 | 4 | 24 | 4 |

**Why it matters.** C-06 records why a league could not settle a default: a
configured value does not say whether anybody changed it. The template has no
such history, so every "what does ESPN default to" question becomes a read.
The trade review window's lack of a mode field beside it is
`docs/research/espn-read-capability-matrix.md` §4.1, established there across
three payloads and a write rather than from this one read.

**Two things sit against claims elsewhere in the handbook.** `MECH-SCHD` said
every ESPN football league is head to head with a knockout league as the
exception; two of the six templates score `WEEKLY_ALL_PLAY_POINTS`, so knockout
is not the only one. The September 6 review carried that into `SCHD-C29`, which
states the departure and sends the reader to the league's own scoring type.
And `TRAD-C06` gives
the default veto threshold as 50% of the uninvolved teams, which is where the
"4 out of 10" in O-04 comes from; the 18 team Knockout template also defaults
to 4, where half its uninvolved teams would be 8, so the default is a flat
number rather than one derived from size. The field is what the platform
enforces rather than a percentage computed at review time, which
`docs/research/espn-read-capability-matrix.md` §7.6 established separately.

---

## O-08: The standard scoring set carries two D/ST band families

**Related claims:** `SCOR-C17`, `SCOR-C02` · **Sources:**
SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901, SRC-OBS-CLIENTSTATS-20260901

The Standard format's enabled categories contain a points allowed family and a
yards allowed family, and the top band of each is worth 5:

| Points allowed | Value | Total yards allowed | Value |
| --- | --- | --- | --- |
| `PA0` 0 | 5 | `YA100` under 100 | 5 |
| `PA1` 1 to 6 | 4 | `YA199` 100 to 199 | 3 |
| `PA7` 7 to 13 | 3 | `YA299` 200 to 299 | 2 |
| `PA14` 14 to 17 | 1 | `YA399` 350 to 399 | -1 |
| `PA28` 28 to 34 | -1 | `YA449` 400 to 449 | -3 |
| `PA35` 35 to 45 | -3 | `YA499` 450 to 499 | -5 |
| `PA46` 46+ | -5 | `YA549` 500 to 549 | -6 |
| | | `YA550` 550+ | -7 |

**This settles C-04 in favour of the D/ST explainer.** A D/ST that has yet to
allow a point or a yard holds 5 for `PA0` and 5 for `YA100`, which is the 10
point start the explainer describes. The Scoring Formats table's standard D/ST
list is the incomplete statement: it omits the yards allowed family entirely.

**A band worth zero is absent from the enabled set rather than present at
zero.** ESPN defines nine points allowed bands and nine yards allowed bands.
The Standard set enables seven and eight of them. The missing ones are `PA18`
(18 to 21), `PA22` (22 to 27) and `YA349` (300 to 349), each of which the
published tables value at zero. A reader deciding whether a category is scored
must therefore treat an absent band as zero rather than as unscored, and a
band's absence is not evidence that the family is absent.

**Confirmed on the wire, not only from the client's own table.** Each family
has nine bands, of which the enabled set carries the non-zero ones above.
Summing a season projection's figures across **all nine** gives 17.0 for both
families, on each of three D/ST entries: the number of games projected. Each
family therefore assigns every game to exactly one of its bands, and the raw
`PTSA` and `YA` season totals beside them land where those distributions
concentrate.

---

## O-09: The playoff start is derived from the regular season length

**Related claims:** `SCHD-C16` · **Source:** SRC-OBS-DEFAULTS-20260901

`docs/research/espn-read-capability-matrix.md` §4.8 carries the field model:
the season is a run of matchup periods, `matchupPeriodCount` is how many are
regular season, `playoffMatchupPeriodLengthByRound` gives each round its own
length, and `matchupPeriods` maps a matchup period to the weeks it spans. What
is new here is that these are the *format template's* values, so they are
ESPN's default rather than one league's choice.

ESPN's Standard default reads `matchupPeriodCount` 14 with rounds of 1 and 2
weeks, and its `matchupPeriods` map ends `{"15": [15], "16": [16, 17]}`. So the
regular season ends in week 14, the playoffs begin in week 15, and the final
runs across weeks 16 and 17.

**Why C-07 has no fixed answer.** Neither published number is a platform
constant. "Playoffs begin in week 15" is what the default happens to produce,
and a league that shortens or lengthens its regular season moves the start with
it. "Each round spans a two week period starting in week 14" is wrong twice
over against the default, since round lengths differ by round and the first
round starts in 15. The mechanic is the derivation, and the week is a read.

---

## O-10: The in game season projection is the projection guide's series

**Related claims:** `PROJ-C07`, `PROJ-C03`, `PROJ-C05` · **Sources:**
SRC-OBS-LEAGUE-20260901, SRC-DOC-CLAY-PROJGUIDE-2026

The guide's per player stat lines were compared against the league applied
season projection for the same players, read the day after the guide's
August 31, 2026 update. The comparison is on the projected statistics, which do
not depend on the reading league's scoring, rather than on fantasy points,
which do:

| Player | Guide | In game |
| --- | --- | --- |
| Bijan Robinson | 17 gm, 287 att, 1372 yd, 8 td, 99 tgt, 76 rec, 708 yd, 3 td | 17.0, 286.51, 1372.36, 8.43, 98.58, 75.78, 707.69, 3.38 |
| Drake London | 17 gm, 159 tgt, 102 rec, 1250 yd, 7 td | 17.0, 158.82, 102.11, 1249.74, 7.27 |
| Trey McBride | 17 gm, 149 tgt, 108 rec, 1023 yd, 5 td | 17.0, 148.95, 107.75, 1022.83, 5.33 |
| Marvin Harrison Jr. | 17 gm, 126 tgt, 69 rec, 954 yd, 5 td | 17.0, 126.04, 68.70, 953.73, 5.03 |

Every figure agrees to the guide's rounding, and the guide's points column
agrees with the applied total the reading league computes. **They are one
series**, published to whole numbers in the guide and carried to full precision
in the game.

**What this licenses.** The guide's methodology statements attach to the value
ESPN applies inside a league, which `PROJ-C07` had left open. The 17 game
framing is now visible in the game as well as in the guide: every player above
projects exactly 17.0 games played, including players whose real availability
is in question.

**Source drift.** The guide was last recorded here at its August 13, 2026
edition and now reads August 31, 2026. Its "Understanding the graphics" block
is unchanged, so `PROJ-C03` and `PROJ-C04` survived the update as written.

---

## O-11: The kicker is an ordinary lineup slot in the read surface

**Related claims:** `ROST-C18` · **Sources:** SRC-OBS-LEAGUE-20260901,
SRC-OBS-DEFAULTS-20260901, SRC-OBS-CLIENTSTATS-20260901

`rosterSettings.lineupSlotCounts` carries every slot the game defines, and the
kicker slot sits among them with a starter count set like any other slot's.
`rosterSettings.positionLimits` carries a roster maximum for the kicker
position alongside every other position's.

The admissibility rule ESPN's two roster slot articles omit comes off the wire.
Every kicker in the player pool carries the same `eligibleSlots`, and the only
starting slot in it is the kicker slot, so that slot admits kickers and kickers
may start nowhere else. `docs/research/espn-read-capability-matrix.md` §4.10
reached the same set from a wider pool read. The client's slot table agrees and
supplies the slot's name.

So the gap `ROST-C18` records is a documentation gap and not a property of the
product.

**One half of the question stays open, for every slot.** No read exposes a
maximum number of *starters* for a slot. The per slot maxima the articles list
have no counterpart in settings, so the kicker's is unstated and unobservable
here, while the others rest on article text alone.

---

## O-12: What the read-only pass could not settle

**Related claims:** `FOUND-C13`, `LINE-C06`

Recorded so that a later session does not re-attempt these expecting a read to
work.

C-11 and C-12 carry what this pass could and could not do for them.

**Three more need writes and three need the season.** The re-drop boundary
(C-02), IR/IL eligibility for an `O` tagged player (C-03) and switching waivers
off mid season (C-10) each need a transaction or a settings change. Waiver run
timing (C-01), the stat correction window (C-09) and same run claim sequencing
need live processing runs and cannot be reached before games are played.

---

## O-13: The season projection is the weeks still to come

**Related claims:** `PROJ-C07`, `PROJ-C09`, `PROJ-C10`, `PROJ-C11` · **Sources:**
SRC-OBS-SEASONPROJ-20260930

`docs/research/espn-read-capability-matrix.md` §11.10 carries the reads, from
September 5 to October 2, 2026, and their values. Four things reach the module
from them. The league-applied season projection is the sum of the player's
weekly projection records over the weeks still to come, through week 18 in a
league whose last period is week 17, and a week ESPN expects him to miss adds
nothing (PROJ-C09). Before the season that is the whole season and equals the
guide's line, so the guide's methodology attaches to it before the season only
(PROJ-C07). A defence's is not that sum. The record stopped updating from
September 13 to at least September 20, so whether it dropped week 1 on its own
was never observed, and the module describes it as it has behaved since
September 22. The record ESPN keeps as rest-of-season, `statSplitTypeId` 2, is
built the same way, carried the weeks still to come during that stretch, and
has not updated since September 20 (PROJ-C10). The sum rests on a weekly
projection record for every week still to come, through 18, each published
ahead of the week it covers; §4.4 of the same record found the same before
week 1 (PROJ-C11).

---

## O-14: A played game reaches later weeks in batches

**Related claims:** `PROJ-C12` · **Sources:** SRC-OBS-PROJBATCH-20261013

`docs/research/espn-read-capability-matrix.md` §11.14 carries the batch times
for weeks 3 to 5 and how a game was judged absorbed. Three things reach the
module from it. ESPN took each played game into the following weeks'
projections in a few batches rather than as games ended: a Sunday-night batch
took in every game then over, a pass the next day took in the Sunday-night
game, and the Monday-night game followed the next morning, with the Thursday
and morning games sometimes taken in by a pass on Sunday afternoon. Each batch
took in every game already over and none still in play, the soonest 2.2 hours
after a final whistle. A kicker's projection moved in the next day's pass in
weeks 4 and 5, and in the Sunday-night batch as well in week 3.

---

## O-15: Trades staged through every outcome

**Related claims:** `TRAD-C26`, `TRAD-C28`, `TRAD-C29`, `TRAD-C30`, `TRAD-C31`,
`TRAD-C32` · **Source:** SRC-OBS-TRADES-20261004

`docs/research/espn-read-capability-matrix.md` §7.5, §7.6 and §7.9 carry the
payloads. Every offer's expiry is 48 hours after it was sent and no league
setting carries the span (TRAD-C28). A
team party to a trade under review posted a veto, which was accepted and, at a
threshold of two, was the vote that ended it (TRAD-C29). An uphold from an
ordinary member is recorded beside the vetoes, but unanimous upholds did not end
a review early and one did not offset two vetoes (TRAD-C30). A trade accepted
under a one-hour window processed one hour later, so ESPN's stated 48 hours does
not bind beneath the setting (TRAD-C26). And in week 4, every trade whose
acceptance plus window fell after the kickoff of any of its players' games was
given the overnight run after Monday night's game as its deadline, and the two
left in review executed in that run; two whose window ended before both
players' kickoffs, one of them with the 1:00 PM slate already under way, were
given the plain sum, and the one not vetoed executed at it (TRAD-C31). On
October 13, ESPN refused every attempt by either side to withdraw an accepted
trade; a veto from the proposer ended it (TRAD-C32).

---

## O-16: A played game moves later weeks by a share of its surprise

**Related claims:** `PROJ-C13` · **Sources:** SRC-OBS-PROJMOVE-20261014

`docs/research/espn-read-capability-matrix.md` §11.15 carries the shares and
how they were tested. ESPN moved each projected stat for every week after a
game by a steady share of how far the player's result beat or missed it: about
a fifth to a quarter for carries and targets, about a tenth for yards, and a
few hundredths for touchdowns, which in points is about a tenth of the points
surprise for each week still to come. Kickers' and defences' projections
barely moved with their own stats.

---

## O-17: A contested waiver run, and the clearing dates around it

**Related claims:** `WAIV-C06`, `WAIV-C10`, `WAIV-C12`, `WAIV-C29`, `WAIV-C30`,
`WAIV-C33`, `WAIV-C34` · **Source:** SRC-OBS-WAIVERS-20261014

`docs/research/espn-waiver-processing.md` carries the claims and the records.
Three teams filed seven claims, chosen so that each candidate sequencing rule
gave a different winner for at least one player. The run due at 3:00 a.m. ET
executed at 3:41:58 and decided all seven within two milliseconds. The winners
match only one rule: the team highest in the order with a claim on an available
player takes its highest-priority such claim and, winning, drops to last before
the next claim, while a claim on a player already taken fails at no cost
(WAIV-C29, WAIV-C30). The order afterwards put the team that claimed nothing
first and the winners behind it in the order of their last win, under the
reset setting, and held hours later (WAIV-C12). Before the run the order was
the playoff seeding exactly reversed and not the draft's (WAIV-C33). Players
dropped by hand cleared at the first 3:00 a.m. run a full day later, and those
the run dropped were given the next night's run (WAIV-C06, WAIV-C10). Before the run,
and on September 30, no player was a free agent and every unrostered player
cleared at the Wednesday run (WAIV-C34).

---

## O-18: Settings, the IR slot and draft lists, probed

**Related claims:** `WAIV-C03`, `WAIV-C27`, `WAIV-C32`, `WAIV-C36`,
`IRIL-C15`, `IRIL-C17`, `DRFT-C20`, `LINE-C06`, `LSET-C14` · **Source:**
SRC-OBS-RULES-20261016

`docs/research/espn-rule-probes.md` carries the payloads and reads. In the
drafted test league in week 6, the commissioner changed the acquisition system
to each of the other three, the Waiver Period to zero hours, and the lineup and
roster lock times together, and every change took and was set back. Under No
Waivers every player then on waivers was a free agent and one was added
outright; restoring waivers gave the others back their clearing times (WAIV-C32,
WAIV-C36, LSET-C14). A scoring-type and a roster-slot change in the same
league were refused because it had drafted, so the draft lock is enforced, only
not for these settings. With Thursday night's game under way, switching the lock
to the week's first game refused a swap of two players who had not played, as
locked, and switching back let it through (LINE-C06). An `OUT` player entered
the IR slot; `QUESTIONABLE`, `DOUBTFUL` and undesignated players were refused as
not injured (IRIL-C15, IRIL-C17). Draft lists were accepted 44 and 2 minutes
before an autopick draft scheduled after midnight, as one had been 43 minutes
before a live snake draft in August (DRFT-C20). Four players dropped within 24
hours of their add, across Eastern midnight, UTC midnight, the nightly run, or
none, all went straight to free agency (WAIV-C03).

---

## O-19: Where traded players land

**Related claims:** `TRAD-C09`, `TRAD-C33` · **Source:**
SRC-OBS-TRADESLOTS-20261018

`docs/research/espn-read-capability-matrix.md` §7.11 carries the trades and the
rosters around each. ESPN's veto article says traded players sit on the bench
until their manager moves them. In a twelve-team test league in week 6,
thirteen trades separated the cases instead. In the twelve that executed, one
of them by completing its review rather than by the commissioner's
push-through, every arrival took a starting slot his new roster had open and he
was eligible for, whether the trade emptied it or an earlier one had, ahead of
the flex where both were open, and went to the bench only where none was. Two
arrivals for one open flex were seated in the order the offer listed them, each
way round against player id. A slot the trade emptied that no arrival fitted
stayed empty, an injured reserve player leaving the IR slot took an open WR
slot rather than the IR slot on his new roster, and the destination slot the
offer names was ignored (TRAD-C09). The commissioner's push-through of a trade
naming a player locked by Thursday's game was refused as locked, and the trade
went on waiting for the end of the week (TRAD-C33).

---

## O-20: Offers made and accepted after kickoff

**Related claims:** `TRAD-C31`, `TRAD-C34` · **Source:** SRC-OBS-TRADEKICKOFF-20261020

`docs/research/espn-read-capability-matrix.md` §7.9.4 carries the trades. In week
6 an offer holding a player whose Thursday game had finished, an offer accepted
while both players' 1:00 p.m. games were in progress, and an offer made while
one player's game was in progress were all accepted without error, the players
in progress reading roster-locked and not trade-locked. Each was given 03:00 ET
on the Tuesday that ended the period as its deadline, the first although its
plain review sum fell before its other player's kickoff, and all three executed
in ESPN's trade task at 03:04 that morning (TRAD-C31, TRAD-C34).

---

## O-21: A week of waiver runs and the reset that ends it

**Related claims:** `WAIV-C06`, `WAIV-C12`, `WAIV-C30`, `WAIV-C33`, `WAIV-C34`,
`WAIV-C37`, `WAIV-C38`, `LINE-C12`, `CORR-C09`, `CORR-C15`, `SCHD-C07` ·
**Source:** SRC-OBS-WAIVERWEEK-20261020

`docs/research/espn-waiver-processing.md` §4 to §8 carry the week. Thursday's
run kept Wednesday's demotions and took claims from the front again, a lost
claim moving nobody and a claim whose drop had gone failing at no cost, and
Friday's run under the move-to-last setting did the same (WAIV-C12). A drop
after 3:00 a.m. but before that night's run executed was given the run 48 hours
on, so the waiver period is measured to the scheduled time (WAIV-C06). Once a
game started, its players could not be dropped and its unrostered players sat
on waivers until the Wednesday after the next week opened (WAIV-C37). At 3:00
a.m. on the Tuesday that opened week 7 the order was rebuilt from the final
standings, an hour before that night's run processed at 4:08 (WAIV-C33,
WAIV-C30, CORR-C15). On the Saturday, an LM settings change that recomputed the
standings rebuilt the order mid-week (WAIV-C38).

---

## O-22: A locked player and a full IR slot

**Related claims:** `IRIL-C20`, `IRIL-C22`, `LINE-C13` · **Source:**
SRC-OBS-IRLOCK-20261101

`docs/research/espn-rule-probes.md` §6 carries the moves. On the Sunday of week
8, two bench players designated injured reserve whose Thursday game was over
were refused an empty IR slot as locked, while a teammate of one whose game had
not started went in (IRIL-C22, LINE-C13). On a team with 16 players outside its
one IR slot and an `OUT` player in it, the occupant's move to the bench was
refused on the roster limit, another `OUT` player's move into the slot was
refused on the slot's limit, and the two together in one transaction executed
(IRIL-C20).

---

## O-23: What a healthy player in the IR slot blocks

**Related claims:** `IRIL-C18`, `IRIL-C19`, `IRIL-C23`, `TRAD-C35`, `TRAD-C36`,
`WAIV-C39` · **Source:** SRC-OBS-IRHEALTHY-20261123

`docs/research/espn-rule-probes.md` §7 carries every attempt. In week 11 the
player swapped into the slot in O-22 read `ACTIVE`, still in it, with nothing in
the team read marking the roster (IRIL-C19). His team's free agent adds and
waiver claims were refused, with and without a drop and with and without an
open roster spot, as were its trade offers that kept him and its acceptance of
another team's offer (IRIL-C18, WAIV-C39, TRAD-C35). Its lineup moves, drops
and offers sending him away went through, offers needing room for the arrival
since his slot frees none, and so did the league manager's add to his own
team. Accepting one of those offers cancelled the other pending offers sharing
players with it, and the IR player could not be offered again until the league
manager's veto ended it (TRAD-C36). He was locked by his game throughout.

---

## O-24: The healthy IR occupant unlocked, then swapped out

**Related claims:** `IRIL-C18`, `IRIL-C20`, `TRAD-C35`, `TRAD-C36`,
`WAIV-C39` · **Source:** SRC-OBS-IRSWAP-20261124

`docs/research/espn-rule-probes.md` §8 carries every attempt. In week 12 the
player of O-23 read unlocked, still healthy in the slot, and his team's add,
claim, offer and acceptance were refused as they had been while he was locked
(IRIL-C18, WAIV-C39, TRAD-C35). With 16 players outside the slot, activating
him alone was refused on the roster limit, moving an `INJURY_RESERVE` player
into the occupied slot alone was refused on the slot's limit, and the two in
one transaction executed (IRIL-C20). Seconds later the team's claim and offer
were accepted, and so was its acceptance of an offer made to it while the
roster was invalid; after that acceptance the players on both sides read
trade-locked (TRAD-C36).

---

## O-25: Claims decided with a healthy player in the IR slot

**Related claims:** `IRIL-C23` · **Source:** SRC-OBS-IRCLAIM-20261202

`docs/research/espn-rule-probes.md` §9 carries the claims. A probe kept all 12
teams of a test league holding three IR players designated out or injured
reserve and one claim with no drop, from November 24. Forty-one claims were
decided at five runs and every one executed. Two of the 12 decided on December
2 belonged to teams whose IR players had lost their designations after the
claim was filed, one of them five days before the run, and those two executed
like the rest (IRIL-C23).

---

## O-26: The trade deadline, at ESPN's default and moved

**Related claims:** `TRAD-C08`, `TRAD-C16`, `TRAD-C24`, `TRAD-C27`, `TRAD-C28`,
`TRAD-C37` · **Source:** SRC-OBS-DEADLINE-20261202

`docs/research/espn-league-settings-probes.md` §1 to §3 carry the writes. At
ESPN's default deadline an acceptance at 11:59:55.8 went through and an offer
and an acceptance at 12:00:00.0 and .4 were refused, and every kind of trade
write after it drew the same refusal, the LM's included; an owner's add and
drop, a claim filed and an LM's add did not, and the claim was decided at the
run two days later, losing the player to another team's claim (TRAD-C08).
Trades accepted before it executed around the ends of their reviews, 1-hour
trades written up to three minutes early and four 24-hour trades 22 to 24
seconds early, the morning after (TRAD-C16, TRAD-C27). Offers made that morning
expired at the deadline and were cancelled seven minutes after it; offers made
under a deadline the LM later moved kept their first expiry (TRAD-C28). A
passed deadline moved later reopened trading, any future moment was accepted
and a past one refused (TRAD-C24), and nothing in the reads changed at the
deadline (TRAD-C37).

---

## O-27: A trade limit

**Related claims:** `TRAD-C13`, `TRAD-C38` · **Source:** SRC-OBS-DEADLINE-20261202

`docs/research/espn-league-settings-probes.md` §4 carries the writes. A trade
added to both teams' counters when it was accepted and a veto took it off.
With a limit of five, a team holding five could not offer or have its own offer
accepted, while another team's offer to it was accepted as pending; a limit of
0 refused the one offer tried (TRAD-C38).

---

## O-28: Lineup slot ceilings and game start limits

**Related claims:** `ROST-C20`, `LINE-C11` · **Source:** SRC-OBS-SLOTS-20261202

`docs/research/espn-league-settings-probes.md` §5 carries the writes. In
a league not yet drafted the kicker, D/ST, tight end and quarterback slots
stopped at their positions' limits, and a raised kicker limit allowed 16 kicker
slots; a drafted league refused added kicker and tight end slots (ROST-C20). A
game start limit was stored as a stat and a value per slot, and refused no
lineup move with nothing yet counted against it (LINE-C11).

---

## O-29: The projected first round and the bracket tiers

**Related claims:** `SCHD-C22`, `SCHD-C30`, `SCHD-C34`, `SCHD-C38` ·
**Sources:** SRC-OBS-BRACKET-20261206, SRC-OBS-CLIENTBRACKET-20261206

`docs/research/espn-playoff-brackets.md` §1 and §2 carry the reads. With week
13 in progress, four test leagues with decided games each served a projected
first round under the view ESPN's playoffs page requests, every entry naming
its tier: seeds 1 and 2 alone in the winner's bracket of a six-team field, the
rest paired in seed order, and the teams that missed the playoffs paired in
seed order in the consolation ladder, an odd one out alone (SCHD-C22,
SCHD-C34, SCHD-C38). The page draws one section per tier, the third, the
winner's consolation ladder, starting with the second round (SCHD-C30).

---

## O-30: Sixteen finished brackets

**Related claims:** `SCHD-C22`, `SCHD-C30` to `SCHD-C34` ·
**Source:** SRC-OBS-FINISHEDBRACKETS-20261206

`docs/research/espn-playoff-brackets.md` §3 transcribes every playoff week of
sixteen finished seasons from leagues outside the project. Fourteen followed
the consolation ladder rule in every game, 29 of 31 week-to-week changes; the
two that did not are ten-team final weeks whose cause the files cannot show
(SCHD-C31). In all 13 carrying final ranks the final week alone decided each
place, five of them against an earlier meeting of the same two teams
(SCHD-C32). Every six-team field gave seeds 1 and 2 the byes and had its
first-round losers meet twice (SCHD-C22, SCHD-C33), and every bye was a scored
entry nobody decided (SCHD-C34).

---

## O-31: The Consolation Ladder and the playoff transaction lock

**Related claims:** `SCHD-C35`, `SCHD-C36`, `SCHD-C37`, `WAIV-C40`, `TRAD-C39` ·
**Sources:** SRC-OBS-CLIENTBRACKET-20261206, SRC-OBS-BRACKET-20261206

`docs/research/espn-playoff-brackets.md` §4 carries the settings page's help
text and the writes. Both settings read off, the ladder on and no team locked,
in all six format templates and every league read, and both were written and
read back in two leagues set up for the playoffs (§5). What either does once
the playoffs are played is not yet seen (SCHD-C36): #637 reads it.

---

## O-32: A played game moves the inputs behind the lines, in steps

**Related claims:** `PROJ-C13` · **Source:** SRC-OBS-PROJMODEL-20261204

`docs/research/espn-projection-model.md` §4 dates the steps. The recorded
weekly lines regenerate from a few inputs per club, defence and player, and
taking a game in moves those inputs: the club's volume and each player's share
of it at the first full pass starting after the game ends, in 224 of 230
club-games; rates and the league's re-rating of every defence at the first
rate pass at or after that, the same pass in 134 club-games and a later one in
88; and typed club and defence values reviewed by hand, usually in Monday's
pass and on Tuesday for the Monday-night game. In points the steps add up to
0.082 to 0.118 of a player's own surprise per later week from week 5 to week
12, the response O-16 measured (PROJ-C13).

---

## O-33: A game start limit flags a slot and removes nothing in a one-week matchup

**Related claims:** `LINE-C11` · **Source:** SRC-OBS-GAMESTART-20261208

`docs/research/espn-league-settings-probes.md` §5 carries the reads. With
limits of 1 on three slots of a four-team test league from December 2 to 8,
ESPN counted each limit's stat over the slot's starters in every matchup, the
twelve already played as soon as the limits were set and week 13 once it was
played, and flagged every slot whose starters recorded the stat with the week
it reached the limit in; clearing the limits removed the flags. No team's total
in any week changed, and in weeks 12 and 13 each equalled the sum of its
starters' points (LINE-C11).

---

## O-34: Budget bids, before and after their run

**Related claims:** `WAIV-C31` · **Source:** SRC-OBS-BIDS-20261205

`docs/research/espn-league-settings-probes.md` §6 carries the bids and reads.
With a budget switched on in a ten-team test league, four teams of three
accounts bid on two players. Before the runs each account read only its own
teams' bids, the LM's included; after them every account read every bid's
result and amount. Of two bids of 12, the one from the team ahead in the
order won, though the other was its team's second claim on the player; only
the winners were charged, and a bid of 0 under a minimum of 1 was refused when
filed (WAIV-C31).

---

## O-35: A bench holds more players than its slot count

**Related claims:** `ROST-C21` · **Source:** SRC-OBS-BENCH-20261215

One installation's league, read through ESPN's API on December 15, 2026 after
the week's last game, showed a team with ten players in the bench slot against
the league's seven bench slots. Its tight end, kicker, and flex slots were
empty, and one more player sat in the IR slot, leaving sixteen players outside
it, the roster's total. The bench's slot count did not cap the bench
(ROST-C21).

---

## O-36: Position limits, counted on the roster a move leaves

**Related claims:** `ROST-C02`, `ROST-C08`, `ROST-C13`, `ROST-C22`,
`ROST-C23`, `TRAD-C17`, `WAIV-C16`, `WAIV-C23`, `WAIV-C41`, `IRIL-C24`,
`LSET-C05` · **Source:** SRC-OBS-POSLIMITS-20261215

`docs/research/espn-position-limits.md` carries the writes and answers. In a
four-team test league on December 15, 2026, the limits were kept per default
position id with `-1` for no limit, and a write replaced the whole map. A
running back limit lowered below two teams' holdings was accepted and moved
nobody; those teams were then refused a trade of receivers, a lineup swap and a
drop of a receiver, each with `TRAN_ROSTER_POSITION_LIMIT_EXCEEDED` naming the
running backs, until each dropped one (ROST-C23). A team whose fifth running
back sat in its IR slot made a trade offer and a lineup move that counting him
would have barred (ROST-C22). Trades, claims and adds were refused unless the
same move dropped a player of the position, a drop at another position not
counting (ROST-C13). An offer was judged on the proposer's roster, and neither
an offer standing nor a trade under review counted toward a limit (TRAD-C17).
Claims over a limit were refused when filed, and at the run of December 16 one
legal when filed failed `FAILED_POSITIONLIMIT` once its limit had been lowered
(WAIV-C41). Free-agent adds followed the same rules, and a receiver eligible at
cornerback was added with every other position capped at zero (ROST-C02,
WAIV-C23).

---

## O-37: Adds and claims naming the IR slot

**Related claims:** `IRIL-C13`, `IRIL-C18`, `IRIL-C25`, `WAIV-C39`, `WAIV-C42`,
`WAIV-C43` · **Source:** SRC-OBS-IRADD-20261216

`docs/research/espn-rule-probes.md` §10 carries the attempts. In a ten-team
test league with one IR slot, adds naming the slot executed onto the bench and
adds naming the bench took an open starting slot; the executed record named
the slot taken, not the one asked for. A full roster refused an add or a claim
whatever slot it named, the league manager's add included, and a claim that
found the roster full at the run failed `FAILED_ROSTERLIMIT` with the slot
empty, including two whose teams activated their IR player after filing
(IRIL-C13). Two claims against one open spot were both accepted and the second
failed once the first executed, in either order. Accepted claims naming the
slot landed on the bench, and a claim naming the bench with a starting slot
open took that slot (IRIL-C25, WAIV-C42, WAIV-C43). Lineup items were
refused in add and claim transactions and add items in roster ones, and an add
or claim dropping a healthy IR occupant drew his refusal (IRIL-C18, WAIV-C39).

---

## O-38: Quick drops of claimed players, and the IR cycle

**Related claims:** `WAIV-C03`, `IRIL-C26` · **Source:**
SRC-OBS-QUICKDROP-20261216

`docs/research/espn-rule-probes.md` §5 carries the drops. In a ten-team test
league, players picked up by a free agent add, a league manager's add and a
waiver claim processed that morning went to free agency when dropped within a
day of the pickup, one of the two claimed players more than 24 hours after his
claim was filed. Players on rosters for more than a day went to waivers, two of
them dropped seconds after a trade moved them. On two full rosters with the IR
slot empty, a claimed and an added player were each dropped, an eligible free
agent added and moved into the slot, and the first player added back, all
within seconds (WAIV-C03, IRIL-C26).

---

## O-39: Seeding under each tiebreaker, and with divisions, after the regular season

**Related claims:** `SCHD-C03` to `SCHD-C06` · **Sources:**
SRC-OBS-SEEDING-20261217, SRC-OBS-FINISHEDBRACKETS-20261206

`docs/research/espn-playoff-seeding.md` carries the writes and the orders. In a
four-team test league with three teams level at 4-5 and each 3-3 against the
others, head to head as the tiebreaker left all three level, points for took
the first of them, and head to head then decided the other two against points
for (SCHD-C05). Points against as the tiebreaker seeded the team that allowed
the most first (SCHD-C06). With two divisions written in, both division winners
took the top seeds, one of them at the same record as a team with more points,
and the tiebreaker picked the winner of the division whose teams were level
(SCHD-C03). In a ten-team league, head to head decided a pair that had met once
and was passed over for three teams, one of whose pairs never met (SCHD-C05).
Fifteen finished seasons from outside the project, seeded again from their
regular seasons, gave ESPN's order every time, in six of them only because
division winners went first (SCHD-C03, SCHD-C04).

---

## O-40: Drops carried in a trade

**Related claims:** `TRAD-C17`, `TRAD-C40`, `ROST-C13` · **Source:**
SRC-OBS-TRADEDROPS-20261218

`docs/research/espn-trade-drops.md` carries the writes and answers. In a
four-team test league on December 18, 2026, an offer took the proposer's drop
and an acceptance the accepting side's, each as a `DROP` item, and neither
moved a player when it was filed. Offers withdrawn, declined, and left to
expire, and trades vetoed under review by a vote and by the league manager,
left every drop player on his team. A
trade the league manager pushed through, and two that ran out a one-hour
review, executed both sides' drops in the record that executed the trade, and
the players went to waivers (TRAD-C40). Over a running back limit of five, an
acceptance with no drop and one dropping a receiver were refused, and one
dropping a running back was taken (TRAD-C17, ROST-C13). A drop player dropped
on his own while his offer stood withdrew the offer; once the trade was
accepted, dropping one on his own was refused as trade-locked and moving one to
the bench was not, and the trade still executed his drop (TRAD-C40).

---

## O-41: Chosen expiries and counters

**Related claims:** `TRAD-C28`, `TRAD-C41`, `TRAD-C42` · **Source:**
SRC-OBS-TRADECOUNTER-20261218

`docs/research/espn-trade-counter-and-expiry.md` carries the writes, the
answers, and what ESPN's web client sends. In a four-team test league on
December 18, 2026, a trade proposal took `expirationDate` as an ISO time or as
epoch milliseconds and kept it to the millisecond, ten days ahead included;
twenty days ahead was cut to the trade deadline, and an hour past was replaced
by 48 hours from the offer. The recipient read the same expiry, and an offer
given four minutes was lapsed by ESPN's trade task 18 seconds before it
(TRAD-C41). A request typed `TRADE_AND_COUNTER` was refused as invalid input.
A proposal naming another offer in `relatedTransactionId` was taken and left
that offer standing; accepting it withdrew the named offer only when the two
shared players (TRAD-C42). ESPN's client keeps an offer open one to seven
days, two by default, and its Decline & Counter sends a decline and opens the
trade builder for a fresh offer.

---

## O-42: Two tied semifinals

**Related claims:** `SCHD-C19` · **Source:** SRC-OBS-PLAYOFFTIE-20261222

`docs/research/espn-playoff-seeding.md` §4 carries the reads. In a four-team
test league with no playoff tie rule set, both semifinals ended 0 to 0. The
nightly run gave each to the higher seed, which was also the home team, writing
the winner as `HOME`, and drew the final and the third-place game from that
(SCHD-C19).

---

## O-43: The undroppable list changes in season

**Related claims:** `WAIV-C18`, `WAIV-C44` · **Source:**
SRC-OBS-UNDROPPABLE-20261218

`docs/research/espn-read-capability-matrix.md` §11.23 carries the reads. ESPN
marked 18 players undroppable in a preseason test league on September 26,
2026, and 12 on December 8 and again on December 17, the same 12 in a test
league and in the template. One player had been added since September and
seven removed. ESPN's article says only that players are put on the list
before the season (WAIV-C18), so the changes are observed rather than
documented. Past seasons' template reads carried between 8 and 19 players
each (WAIV-C44).
