---
id: MECH-DRFT
title: Drafts, draft order, and keepers
topics: [draft, snake, salary-cap, autopick, offline, keepers, pick-trading]
applicability: ESPN Fantasy Football; several draft methods are LM-only
season: 2026
last_verified: 2026-10-16
evidence:
  - SRC-HC-15713607159060
  - SRC-HC-15715036634004
  - SRC-HC-360000037931
  - SRC-HC-360000038011
  - SRC-HC-360000038151
  - SRC-HC-360000038231
  - SRC-HC-360000042692
  - SRC-HC-360000042712
  - SRC-HC-360000070552
  - SRC-HC-360000137892
  - SRC-HC-360000139352
  - SRC-HC-360000139452
  - SRC-HC-360000140711
  - SRC-HC-360000140891
  - SRC-HC-360000140911
  - SRC-HC-360000140951
  - SRC-HC-360000140991
  - SRC-HC-360000141091
  - SRC-HC-360003780852
  - SRC-HC-360012409752
  - SRC-HC-4407164936980
  - SRC-HC-46879704879892
  - SRC-OBS-RULES-20261016
---

# Drafts, draft order, and keepers

## Core mechanics

The draft fills every roster slot on every team and is the hard boundary of
league configuration: most settings lock when it starts (`MECH-LSET`)
[DRFT-C01].

Four draft methods exist; Standard leagues offer the first two [DRFT-C02]:

| Method | Shape |
| --- | --- |
| Live snake | Round order reverses each round — 1-10, 10-1, 1-10 [DRFT-C03] |
| Salary cap | Nomination and competing offers against a per-team budget [DRFT-C04] |
| Autopick | The system drafts for everyone from saved lists on a schedule [DRFT-C05] |
| Offline | Managers draft elsewhere; the LM types in the results [DRFT-C06] |

The draft outcome sets the initial waiver order: inverse of the snake draft
order, or most unspent budget first after a salary-cap draft, where a tie goes
to the team that completed its roster first (`MECH-WAIV`) [DRFT-C07].

A **draft list** (pre-ranking) is the ordered player list the system uses when
autopicking for a manager, whether by design or because the manager is absent
or disconnected [DRFT-C08]. With no list saved, ESPN's default rankings are
used [DRFT-C09].

**Keepers** are players retained from the previous season rather than
redrafted, and they exist only in LM leagues [DRFT-C37]. Keeper rounds are
non-snake even inside a snake draft, so with two keepers rounds 1 and 2 both
run in draft order before snaking resumes [DRFT-C24]. Selections lock at a date
the LM sets, defaulting to one hour before the draft, and only the LM can
change a selection afterwards [DRFT-C19] [DRFT-C34].

**Resetting a draft is irreversible, and it restarts the season at the week of
the reset rather than at week 1** — a reset after week 3 makes the season begin
at week 4 with weeks 1 to 3 erased [DRFT-C27].

## Concepts and terminology

**Autopick** is the system drafting on a manager's behalf. **Auto-offer** is
its salary-cap equivalent, bidding up to a randomly determined share of a
player's preset salary limit [DRFT-C10]. The **player queue** is an in-draft
shortlist; queued players are taken first when autopick fires [DRFT-C11].
**Keepers** are players retained from the previous season instead of being
redrafted.

## Controlling settings

| Setting | Notes | Lock point |
| --- | --- | --- |
| Draft type | Snake, salary cap, autopick, or offline | Draft [DRFT-C12] |
| Draft date and time | Chosen from available slots | Draft [DRFT-C12] |
| Draft order | Manually set by the LM, or random | Draft [DRFT-C13] |
| Seconds per pick | Default 30, adjustable in 5-second increments | Draft [DRFT-C14] |
| Draft pick trading | Requires a manually set draft order | Draft [DRFT-C15] |
| Current-season keeper rules | Count and lock date | Draft [DRFT-C16] |
| Next-season keeper rules | — | Never locks [DRFT-C16] |
| Reset draft | Undoes the whole draft | End of season [DRFT-C17] |

An unset draft order is randomly determined one hour before the draft
[DRFT-C13].

## Lifecycle and timing

Deadlines cluster around the hour before the draft [DRFT-C18]:

- LM leagues must be full **at least 61 minutes** before the scheduled draft;
  a league not full at 60 minutes is reset and must be rescheduled.
- Draft settings, including rescheduling, are editable until **one hour**
  before a live draft.
- Autopick-draft settings are editable until **2:59 a.m. ET** on the draft day.
- Offline-draft settings are editable until the LM begins entering results.
- Managers may enter a live draft from **one hour** before the start.
- A manager's draft list stays editable until a live or autopick draft starts,
  its final hour included [DRFT-C20 · observed].
- Keeper lock defaults to one hour before the draft and is LM-adjustable until
  the draft room opens [DRFT-C19].

## Legality and enforcement

Autopick respects roster legality: each pick must fit an open slot and must not
exceed position limits [DRFT-C05].

In a salary-cap draft a team must retain at least $1 per unfilled roster slot,
so the maximum offer shrinks as the roster fills; the app greys out the offer
buttons once that ceiling is reached [DRFT-C21]. Unspent budget does not carry
into the season and confers no advantage [DRFT-C22].

## Interactions

- Keeper selections interact with pick trading: in keeper leagues, pick trades
  must happen before the keeper deadline, and a trade conveys a **round**, not
  a specific pick — so an LM reordering the draft changes what was traded for
  [DRFT-C23].
- Keeper rounds are **non-snake**, even in a snake draft: with two keepers,
  rounds 1 and 2 run 1-10, 1-10, and snaking resumes in round 3 [DRFT-C24].

## Failure behavior

- A league that is not full does not convert to draft mode. Standard-league
  drafts in the lobby are pushed back in five-minute increments until the
  league fills, and ESPN may merge two five-team leagues at its discretion
  [DRFT-C25].
- A disconnected manager is placed on autopick, or auto-offer in a salary-cap
  draft [DRFT-C26].
- **Resetting a draft is unrecoverable, and it restarts the season from the
  week of the reset rather than from week 1.** A reset after week 3 makes the
  season begin at week 4 with weeks 1 to 3 erased [DRFT-C27].
- Undoing a single pick undoes every pick made after it [DRFT-C28].

## Edge cases

- Trading for more picks than there are rounds ends that team's draft early at
  its roster maximum; trading away picks without replacement leaves empty slots
  to fill from free agency after the draft [DRFT-C29].
- Disabling pick trading returns all traded picks to their original teams while
  leaving any players traded alongside them where they are; the LM must move
  those back by hand [DRFT-C30].
- In salary-cap drafts, failing to nominate within 30 seconds auto-nominates
  the top queued player, or else the highest-salary player available; the
  default opening offer is $1, and offers inside the last 10 seconds reset the
  clock to 10 seconds [DRFT-C31].
- Keeper salaries exist only in salary-cap leagues, carry a $1 minimum, and
  must leave each team able to fill a full roster [DRFT-C32].
- Custom keeper rounds require a snake or autopick draft and a manually set
  draft order; changing the draft order afterwards reverts the selections
  [DRFT-C33].
- The LM may select keepers on another team's behalf, and after the keeper lock
  passes only the LM can change a selection [DRFT-C34].

## Evidence and unknowns

ESPN's keeper article calls keeper leagues "also known as Dynasty leagues".
Those are conventionally distinct formats in wider fantasy usage; the term is
recorded as ESPN uses it and no separate dynasty mechanism was found
[DRFT-C35 · observed].

ESPN's articles give three deadlines for editing a draft list: midnight the day
before, one hour before, and the draft itself. Lists written 43 minutes before a
live snake draft in August 2026, and 44 and 2 minutes before an autopick draft
scheduled after midnight in October, were each accepted; a list is refused once
the draft is running [DRFT-C20 · observed]. See `evidence/contradictions.md`
C-08. Salary-cap and offline drafts were not tried.

Two draft-order questions are unaddressed by any source found: how a randomly
determined order is generated, and whether the LM can change the order after
it is randomized but before the draft [DRFT-C36 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| DRFT-C01 | documented | SRC-HC-360012409752 | Most settings lock when the draft starts. |
| DRFT-C02 | documented | SRC-HC-360003780852 | Four methods; Standard offers snake and salary cap. |
| DRFT-C03 | documented | SRC-HC-360000139452 | Snake order reverses each round. |
| DRFT-C04 | documented | SRC-HC-360000037931 | Salary-cap nomination and offer format. |
| DRFT-C05 | documented | SRC-HC-360000042712 | Autopick selection rule and legality constraints. |
| DRFT-C06 | documented | SRC-HC-360000140891 | Offline draft is LM-only and manually entered. |
| DRFT-C07 | documented | SRC-HC-4407164936980 | Draft outcome sets the initial waiver order, including the salary-cap tiebreak. |
| DRFT-C08 | documented | SRC-HC-360000139452 | Draft lists are the disconnection fallback. |
| DRFT-C09 | documented | SRC-HC-360000042712 | Default ESPN rankings used when no list is saved. |
| DRFT-C10 | documented | SRC-HC-360000139352 | Auto-offer bids a random share of the preset salary limit. |
| DRFT-C11 | documented | SRC-HC-360000140911 | Queued players are drafted first on autopick. |
| DRFT-C12 | documented | SRC-HC-360012409752 | Draft type and date lock at the draft. |
| DRFT-C13 | documented | SRC-HC-360000140951 | Manual or random order; randomized one hour before. |
| DRFT-C14 | documented | SRC-HC-360000140711, SRC-HC-360000042692, SRC-HC-46879704879892 | 30-second default, 5-second increments. |
| DRFT-C15 | documented | SRC-HC-360000137892 | Pick trading requires a manually set order. |
| DRFT-C16 | documented | SRC-HC-360012409752 | Current-season keeper rules lock at the draft; next-season rules never do. |
| DRFT-C17 | documented | SRC-HC-360012409752 | Reset draft is an end-of-season lock. |
| DRFT-C18 | documented | SRC-HC-360000140951, SRC-HC-360000139452 | The pre-draft deadline cluster. |
| DRFT-C19 | documented | SRC-HC-360000070552 | Keeper lock default and adjustability. |
| DRFT-C20 | observed | SRC-HC-360000042712, SRC-HC-360000038151, SRC-HC-360000139452, SRC-HC-360000038231, SRC-OBS-RULES-20261016 | A draft list is editable until the draft starts. Resolves C-08. |
| DRFT-C21 | documented | SRC-HC-360000038011 | $1-per-slot reserve and the offer ceiling. |
| DRFT-C22 | documented | SRC-HC-360000037931 | Unspent budget does not carry over. |
| DRFT-C23 | documented | SRC-HC-360000141091 | Keeper-league pick trades convey a round, before the keeper deadline. |
| DRFT-C24 | documented | SRC-HC-360000070552 | Keeper rounds are non-snake. |
| DRFT-C25 | documented | SRC-HC-360003780852, SRC-HC-360000038231 | Unfilled leagues are delayed or merged. |
| DRFT-C26 | documented | SRC-HC-360000139352 | Disconnection places a manager on autopick or auto-offer. |
| DRFT-C27 | documented | SRC-HC-360000140991 | Reset is irreversible and restarts the season at the current week. |
| DRFT-C28 | documented | SRC-HC-360000140711 | Undoing a pick undoes all later picks. |
| DRFT-C29 | documented | SRC-HC-360000141091 | Consequences of trading picks in excess or deficit. |
| DRFT-C30 | documented | SRC-HC-360000137892 | Disabling pick trading returns picks but not players. |
| DRFT-C31 | documented | SRC-HC-360000038011 | Nomination timeout, default offer, and clock reset. |
| DRFT-C32 | documented | SRC-HC-15715036634004, SRC-HC-360000070552 | Keeper salaries: salary-cap only, $1 minimum, full-roster constraint. |
| DRFT-C33 | documented | SRC-HC-15713607159060 | Custom keeper rounds require snake/autopick and a manual order. |
| DRFT-C34 | documented | SRC-HC-360000070552 | LM may select keepers for a team; post-lock changes are LM-only. |
| DRFT-C35 | observed | SRC-HC-360000070552 | ESPN equates keeper and dynasty leagues. |
| DRFT-C37 | documented | SRC-HC-360000070552 | Keepers are available only in League Manager leagues. |
| DRFT-C36 | unresolved | — | Randomization method and post-randomization editing are unpublished. |
