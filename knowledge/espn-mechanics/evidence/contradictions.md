# Recorded contradictions

**Recorded:** August 15, 2026 ·
**Extended:** September 1, September 6, October 12, October 14, October 16, October 17, November 23, December 2 and December 15, 2026 ·
**Applicability:** 2026 NFL season

Places where ESPN's own current documentation disagrees with itself. Each is
preserved rather than resolved by synthesis: choosing one reading and writing
it as settled fact would erase evidence a later observation needs.

Every entry names the claim it belongs to, so the handbook and this file cannot
drift apart — the module states the mechanic, this file states why it is
uncertain.

A contradiction is resolved only by an observation of actual platform behavior
or by ESPN republishing consistently. A read-only pass over live ESPN state on
September 1, 2026 resolved C-04, C-06 and C-07, narrowed C-05 and C-11, and
established that C-12 cannot be answered without a write. The acceptance review
of September 6, 2026 re-read every cited article against the claim it backs and
added none: the two candidates it raised were a standing reservation of rights
and an observation narrower than a published sentence, and neither is this
file's subject. Trades staged in the test league on October 4, 2026 resolved
C-05, and a waiver run staged there on October 14, 2026 resolved C-01. Settings
changes, roster moves and draft list writes staged on October 15 and 16, 2026
resolved C-02, C-03, C-08, C-10 and C-12. Seeding tiebreakers set there on
October 17, 2026, with ESPN's settings page text, resolved the rest of C-06.
Position limits set in the test league on December 15, 2026 resolved C-14.

---

## C-01 — When a waiver run happens

**Claim:** `WAIV-C10` · **Sources:** SRC-HC-360012531592,
SRC-HC-360000041152, SRC-HC-360000036711

Three current articles state the processing time three ways:

- "The Standard league waiver process **begins** daily between 3 a.m. and
  5 a.m. ET."
- "The waiver period usually **expires** between 3 a.m. and 5 a.m. ET, all the
  claims from that period will be processed based on the waiver order."
- "Waivers are typically processed daily **around 3:00 AM ET**."

The first two disagree about whether the window bounds the start or the
expiry; the third narrows it to a point without saying which event it times.

**Consequence:** the processing instant is underdetermined, not impossible — a
run at 3:05 a.m. ET satisfies all three readings at once. What no source gives
is a bound tight enough to schedule against, or a statement of which event the
published window measures.

**Resolved, October 14, 2026, by observation.** The run is due at 3:00 a.m. ET
every night, and that instant is what a waiting player's clearing time and a
claim's processing time both name. It executes some minutes later, between
3:08 and 3:47 a.m. ET in September and at 3:36 and 3:41 a.m. on October 13 and
14, deciding every claim at once. So the "around 3:00 a.m." reading names the
run and the later edge of the band names when it lands. See O-17.

---

## C-02 — Whether a re-dropped player returns to waivers

**Claim:** `WAIV-C03` · **Sources:** SRC-HC-360012531592,
SRC-HC-360000036711

- Waiver Period: "a player who is added and released **on the same day** will
  remain a free agent."
- Claim a Player Off Waivers: "If a player is on a team for **less than 24
  hours** and is dropped, they usually become a Free Agent immediately. If a
  player is on a team for **more than 24 hours** and is dropped, they are placed
  on Waivers."

Same-calendar-day and 24-hours-rostered are different tests and disagree for a
player added late one day and dropped early the next. **Consequence:** whether
such a player is immediately addable is unpredictable from documentation. The
Players page is the fact; the transaction log is not (`WAIV-C26`).

**Resolved, October 16, 2026, in favour of 24 hours.** In the test league, four
players were each dropped within 24 hours of their add, one across Eastern
midnight, one across UTC midnight, one across the nightly run, and one across
none. All four went straight to free agency. A calendar-day test would have
sent the first back to waivers. See O-18.

---

## C-03 — Which designations may occupy an IR/IL slot

**Claim:** `IRIL-C15` · **Sources:** SRC-HC-115003849911,
SRC-HC-115003860512, SRC-HC-360035123032

- Players on Injured Reserve: "players with either the Out (O) or
  Injured/Reserve (IR) status may be placed into the IR slot."
- Moving Players on and off IR/IL: "Only players with the (IR), (IL), or (O)
  tag can be placed on the IR/Injury List slot."
- How does IR/IL impact Waivers: "**Only players with the IR (Injured Reserve)
  or IL (Injury List) tag are eligible**; the day limit does not matter."

The third omits `O`, which the other two admit. **Consequence:** whether an
`O`-tagged player may be parked in the slot is documented both ways, and
getting it wrong blocks every acquisition the team attempts. The two-of-three
majority favors `O` being eligible, but that is a vote rather than evidence.

**Resolved, October 15, 2026, in favour of the two.** In the test league an
`OUT` player's move from the bench into the IR slot was accepted, as was an
`INJURY_RESERVE` player's, while `QUESTIONABLE`, `DOUBTFUL` and undesignated
players were each refused as "not injured". See O-18.

---

## C-04 — Whether standard D/ST scoring includes yards allowed

**Claim:** `SCOR-C17` · **Sources:** SRC-HC-115003847231,
SRC-HC-360003914032

The D/ST explainer: "Your D/ST begins each game with 10 points (in standard
scoring). At the time, they've given up 0 points. (worth 5 points), and they've
allowed 0 offensive yards to their opponent (worth 5 points)."

The Scoring Formats table's standard D/ST list contains points-allowed bands
and no yards-allowed category; yards-allowed bands appear only under custom
options, and the standard "0 points allowed" value is 5.

**Consequence:** the standard D/ST baseline is either 5 or 10 points depending
on which article is right. Read the league's enabled categories rather than
either statement.

**Resolved, September 1, 2026, in favour of the explainer.** ESPN's Standard
format template enables both a points allowed family and a yards allowed
family, and the top band of each is worth 5, so an unscored D/ST holds 10. The
Scoring Formats table is the incomplete statement: it omits the yards allowed
family. See O-08, which also records that a band ESPN values at zero is absent
from the enabled set rather than present with a zero, so absence is not
evidence a family is missing.

---

## C-05 — How long trade review lasts

**Claim:** `TRAD-C26` · **Source:** SRC-HC-360000036731 (a single article,
contradicting itself)

- "League Managers can determine the duration of this review period: 1 day is
  the default, 2 days, 3 days, No Trade Review."
- Three paragraphs later: "There is a **48-hour** trade review period after a
  trade is accepted, during which team managers can review it."

**Consequence:** the review length cannot be inferred at all. It is a
configured value and must be read from the league.

**Narrowed, September 1, 2026.** The setting is a plain count of hours,
`tradeSettings.revisionHours`, defaulting to 24 across every format template,
and no mode field sits beside it. So "1 day is the default" is right and the
article's list of 1, 2, 3 or none is a set of offered values rather than the
shape of the field. Whether 48 hours binds as a floor underneath a configured
value is still open: it is a question about what the platform enforces during a
review, which no settings read answers. See O-07.

**Resolved, October 4, 2026, in favour of the setting.** A trade accepted under
a one-hour window processed one hour later, and one under the default 24 hours
before the season processed 24 hours later to the second. The 48 hours binds
nowhere beneath the configured count. See O-15.

---

## C-06 — The playoff seeding tiebreaker order

**Claim:** `SCHD-C04` · **Sources:** SRC-HC-360036952471,
SRC-HC-360004507992, SRC-HC-115003870271

A default exists and the League Manager may change it — every source agrees on
that much. They disagree about what the default *is*.

Points For first, stated three ways:

- Regular Season Matchup Tiebreakers: the LM picks one primary criterion, "and
  if they choose to do nothing, then they're stuck with the default order shown
  below" — listing "Overall points scored (**default setting for all leagues**
  unless changed by League Manager)" first.
- Public-league schedule article: "Overall Points-For, Head-to-Head Record,
  Division Record, Overall Points-Against, Coin Flip."
- Playoff Seeding, in its own opening note: "In **all public leagues**, Points
  For is the first seeding tiebreaker."

H2H first, stated once:

- H2H Points League: "Standard Tiebreaker Sequence — Step 1 H2H Record",
  with no scoping note, in the article that also states it governs every ESPN
  Fantasy Football league.

The Playoff Seeding article is **not** a fourth voice for H2H: it opens "This
FAQ mainly applies to leagues that use H2H record as the first seeding
tiebreaker", so its H2H-first walkthrough describes a configuration rather than
the default.

**Consequence:** three older sources say Points For, one newer and
football-scoped source says H2H. Reading an existing league cannot settle it,
because a configured value does not reveal whether it was ever changed. A
league created and left untouched would show the default directly.

**Resolved, September 1, 2026, in favour of Points For.** A league was not
needed. `leaguedefaults/{formatId}` returns a format's settings without any
league behind them, so nothing can have changed what it carries. Every format
that scores head to head on points, which is every ordinary football format,
reads `playoffSeedingRule: TOTAL_POINTS_SCORED`. Only the two all play formats
read `H2H_RECORD`, and those are not what the H2H Points League article is
about. See O-07.

**What the modules take from this is the mechanism, not the answer.** The
primary criterion is exposed per league and read live, so the agent never needs
the published default and nothing it does changes with it.

**The sequence after it was settled October 17, 2026.** ESPN's settings page
offers the League Manager one choice, "Playoff Seeding Tie Breaker", among
`H2H_RECORD`, `TOTAL_POINTS_SCORED`, `INTRA_DIVISION_RECORD` and
`TOTAL_POINTS_AGAINST` for a points league, and its help text reads: "Pick a
tiebreaker for teams with identical records at season's end. If that doesn't
settle it, we'll use head-to-head record, points scored, division record,
points allowed, then a coin flip." Nothing else is configurable, so no field is
missing. Each published ordering is that fixed sequence behind a different
first pick, which is why they disagree only at the top.

Set four ways in the test league the same day, the configured criterion moved
the seeds at once, and two teams level on record, division record and
head-to-head were separated by points for although points against favoured the
other. Head-to-head record has not yet been seen deciding a tie. See
SRC-OBS-CLIENTTIEBREAK-20261017 and SRC-OBS-SEEDING-20261017.

---

## C-07 — When the playoffs start

**Claim:** `SCHD-C16` · **Sources:** SRC-HC-360000065991,
SRC-HC-115003883552

- Length of Fantasy Football Season: fourteen regular-season weeks, "Playoffs
  will begin in **Week 15** and finish in Week 18."
- Playoff Schedule: "Each round of the playoffs spans a two-week period
  starting in **week 14** of the NFL regular season, unless adjusted by the
  League Manager."

Fourteen regular-season weeks and a week-14 playoff start cannot both hold.

**Consequence:** week 14 is either the last regular-season week or the first
playoff week. Read the league's schedule.

**Resolved, September 1, 2026: neither number is a constant.** The playoff
start is derived from the regular season length rather than fixed. Under
ESPN's Standard default the regular season is 14 matchup periods, so the
playoffs begin in week 15 and the final spans weeks 16 and 17. The Playoff
Schedule article is wrong twice against that default, since round lengths
differ by round and the first round is one week. See O-09.

---

## C-08 — When a draft list can last be edited

**Claim:** `DRFT-C20` · **Sources:** SRC-HC-360000042712,
SRC-HC-360000038151, SRC-HC-360000139452, SRC-HC-360000038231

- Autopick Draft, and the post-draft autopick article repeating it: "Draft
  lists can be edited until **midnight the day before** the scheduled draft."
- Live Online Snake Drafts: "You may edit your draft list as often as you like,
  up until **one hour before** your scheduled draft time."
- Draft Dates: "Draft lists can be modified **until the team's draft is held**",
  with a recommendation to save an hour ahead.

Some of the divergence is plausibly per-method, but Draft Dates contradicts
both without qualification.

**Consequence:** the deadline is unpredictable from documentation across a
window running from midnight the previous day to the draft itself.

**Resolved, October 15, 2026, in favour of Draft Dates.** A list written 43
minutes before a live snake draft on August 2 was accepted, and lists written
44 and 2 minutes before an autopick draft scheduled after midnight on October
15 were accepted and stored as sent. A running draft refuses the write. So the
list is editable until a live or autopick draft starts; salary-cap and offline
drafts were not tried. See O-18.

---

## C-09 — How long stat corrections can arrive

**Claim:** `CORR-C13` · **Source:** SRC-HC-360000099732 (a single article,
contradicting itself)

- "This type of stat correction can appear up to **seven (7) days** after the
  game was played" — stated for both post-game adjustments and corrections.
- "The deadline for all weekly scoring or stat corrections made by the system
  during the season is the **Saturday following the week of the game** in
  question."

For a Monday-night game the seventh day falls after that Saturday, so the two
cannot both bind.

**Consequence:** the outer bound on a settled score is uncertain by several
days for late-week games. The article is also among the oldest cited here
(edited February 2025), which raises the chance one statement is simply stale.

---

## C-10 — Whether waivers can be switched off mid-season

**Claim:** `WAIV-C32` · **Sources:** SRC-HC-360000041152,
SRC-HC-360012531592, SRC-HC-360012409752

- Waivers Overview lists "No Waivers" as one of the four player acquisition
  systems, under the heading "(This setting is locked at the start of the
  draft)".
- Waiver Period lists "No Waivers" among the LM's waiver-period options, in an
  article stating that "In LM leagues, the Waiver Period setting can be changed
  by the League Manager **at any time during the season**".
- The settings-lock table agrees with both at once: "Player Acquisition
  System: Your Draft" and "Waiver Period: Never Locks".

The same words name a draft-locked system and an always-editable setting.

**Consequence:** whether an LM can turn waivers off after the draft has two
documented answers. A third statement — that eliminating waivers leaves
already-waived players on waivers until the following day (`WAIV-C27`) —
implies the change *is* possible mid-season, but it describes the transition
rather than granting the permission.

**Resolved, October 15, 2026: both readings name real settings, and neither
locks at the draft.** In week 6 the test league's commissioner switched the
acquisition system to each of the other three and set a zero-hour Waiver
Period, and each took, while a scoring-type and a roster-slot change were
refused because the league had drafted. See O-18.

---

## C-11 — How many teams a Standard league holds

**Claim:** `FOUND-C13` · **Sources:** SRC-HC-360000038411,
SRC-HC-115003927611

- Draft Schedule Issues, edited April 2026: "In Standard (Public) leagues, the
  draft will only start once all **8-, 10-, or 12-team** managers have joined."
- League Types, last edited August 2021: "Public (Standard) **10-team**
  standard scoring leagues that use fixed rule settings."

**Consequence:** whether a Standard league is always ten teams changes the
denominator of every league-relative calculation, including the veto threshold
worked examples in O-04. The 2021 article is the older of the two by five
years, which is the likeliest explanation, but neither is marked superseded.

**Narrowed, September 1, 2026, and its consequence removed.** Every format
template that scores head to head on points reads `size` 10; only Knockout
departs from it, at 18. That is ESPN's default rather than the sizes its public
league catalog offers at join time, which is a property of the join flow and
not of any settings read, so the published disagreement is not settled. It no
longer matters: `settings.size` is read per league, so no league relative
calculation reaches for a documented figure. See O-07.

---

## C-12 — When the roster lock time stops being editable

**Claim:** `LINE-C06` · **Sources:** SRC-HC-115003938712,
SRC-HC-360012409752

- Lineup Lock Times: "In League Manager leagues, the League Manager (LM) may
  change the Lineup Lock Time settings **up until one hour prior to the
  draft**."
- League Settings & Roster Lock Times, in the settings-lock table:
  "Roster Locktime: **Your Draft**" — the lock point meaning editable only
  until the draft begins.

**Consequence:** the last hour before a draft is either the final chance to
change the setting or already too late. The lock-times article was last edited
in 2020 and the settings table in 2026, which is a reason to prefer the table
but not evidence for it. Both agree the setting is fixed once the draft starts.

**Still open, and out of reach of a read.** This asks whether a setting can be
changed at a moment, not what it holds. Settling it needs a settings write
attempted inside the final hour before a draft, against an undrafted league,
under commissioner credentials.

**Resolved, October 15, 2026: neither deadline holds.** The write this asked
for was accepted 44 and 2 minutes before a draft in an undrafted test league.
In the drafted test league in week 6 it was accepted too, and with Thursday
night's game under way the first-game lock it set refused a swap of two
players who had not played, while the default let the same swap through. The
setting stays editable through the draft and the season. See O-18.

---

## C-13: Whether a claim survives its IR occupant turning healthy

**Claim:** `IRIL-C23` · **Sources:** SRC-HC-360029528571, SRC-HC-360035123032

- Reasons Why a Waiver Pickup May Not Process: "Teams are not allowed to make
  claims if they have an ineligible player in the IR slot. If you have a
  healthy player in IR, the claim will not process."
- How does the IR/IL impact Waivers: "If you have a player on your IR/IL who
  becomes healthy between when you made the waiver claim and when the claim
  processes, the claim will go through as normal."

**Consequence:** a claim filed while the occupant was eligible either survives
his designation clearing or is lost at the run, and a manager cannot tell which
from either article.

**Partly observed, November 23, 2026.** The first sentence of the first
article holds: with a healthy player in the slot, a new claim was refused when
filed. That leaves a claim filed before the designation cleared, which needs a
designation to clear between a claim and its run. See O-23.

**Resolved, December 2, 2026, in favour of the second article.** In a test
league kept with a claim standing on every team, two claims were decided at the
December 2 run with players two to five days healthy in their teams' IR slots,
and both executed. The slot is checked when a claim is filed, as the first
article's first sentence says, and not when it is processed. See O-25.

---

## C-14: Whether a roster maximum is set per slot or per position

**Claims:** `ROST-C08`, `LSET-C05` · **Sources:** SRC-HC-115003902651,
SRC-HC-360000036711, SRC-HC-4407164936980, SRC-HC-115003850391,
SRC-HC-360000042712, SRC-HC-360012409752

- Roster Settings: "The maximum number of players allowed for each slot",
  set "via the pull-down menus in the starters and max on roster columns".
- Claim a Player Off Waivers, Waiver Order Overview, Proposing and Accepting
  Trade Offers, and Autopick Draft: "the LM may set a cap on the number of
  players at a given position who can be on a single roster."
- League Settings & Roster Lock Times names the setting "Positional Limits".

**Consequence:** a manager cannot tell whether a combination slot such as FLEX
carries a maximum of its own, or whether a maximum binds the players in a slot
or the players of a position.

**Resolved, December 15, 2026, in favour of the position.** The league settings
read carries one maximum for each default position id beside the starter count
for each slot, and none for a slot (`docs/research/espn-read-capability-matrix.md`).
Every refusal names "default position" and the position, and a limit set on a
position bound the players of that position whatever slots they held. See O-36.
