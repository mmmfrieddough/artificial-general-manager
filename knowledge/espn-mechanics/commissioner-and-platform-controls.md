---
id: MECH-LMGR
title: League-manager powers and the ESPN boundary
topics: [league-manager, commissioner, lm-tools, platform-controls, authority]
applicability: ESPN Fantasy Football; most powers exist only in LM leagues
season: 2026
last_verified: 2026-08-15
evidence:
  - SRC-HC-115003845711
  - SRC-HC-115003849751
  - SRC-HC-115003850331
  - SRC-HC-115003850351
  - SRC-HC-115003850751
  - SRC-HC-115003873831
  - SRC-HC-115003886632
  - SRC-HC-115003914792
  - SRC-HC-115003927711
  - SRC-HC-115003927771
  - SRC-HC-15713607159060
  - SRC-HC-360000036731
  - SRC-HC-360000042692
  - SRC-HC-360000070552
  - SRC-HC-360000071172
  - SRC-HC-360000140711
  - SRC-HC-360000140991
  - SRC-HC-360012409752
  - SRC-HC-360012530592
  - SRC-HC-4407164936980
  - SRC-HC-4409019593108
  - SRC-HC-46844252151572
  - SRC-HC-47147268858900
  - SRC-HC-47160137571988
  - SRC-HC-47160849553940
  - SRC-HC-8181547483924
---

# League-manager powers and the ESPN boundary

## Core mechanics

Three parties can change something about a league, and they are not
interchangeable [LMGR-C01]:

| Party | Scope |
| --- | --- |
| **ESPN** | Owns Standard-league rules, the undroppable list, position eligibility, stat data, and the platform's lock schedule |
| **League Manager** | Owns everything configurable in an LM league, plus discretionary intervention in it |
| **Team manager** | Owns only their own roster, lineup, and transactions |

In an LM league the League Manager is described as **the ultimate authority**
over league business, trades, rule infractions, and disputes, with decisions
that are "final and irreversible", and the right to change the game and the
rules as the season progresses [LMGR-C02].

That authority is nonetheless **bounded by the platform in two ways**:

- A setting past its lock point cannot be changed by the LM either
  (`MECH-LSET`) [LMGR-C03].
- Some things are simply not the LM's to set — most clearly, a player's
  position eligibility [LMGR-C04].

In a Standard league there is no League Manager at all: ESPN acts as
commissioner and is the first point of contact [LMGR-C05].

## Concepts and terminology

**LM Tools** is the commissioner console. The **league creator** is the person
who made the league; LM powers can be reassigned to another manager, but the
creator cannot be removed from the league and always keeps a place in it
[LMGR-C06]. A manager who receives LM powers does not receive all of them —
deleting the league stays with the creator [LMGR-C25].

## Controlling settings

Documented LM capabilities, beyond the settings catalog in `MECH-LSET`:

| Power | Detail |
| --- | --- |
| Roster moves | Add or drop players on any team through LM Tools [LMGR-C07] |
| Score adjustment | Add or subtract points for a week in an H2H points league [LMGR-C08] |
| Trade authority | Push a trade through, veto it, or uphold it regardless of the vote [LMGR-C09] |
| Waiver authority | Reverse a claim; edit the waiver order in standard-waiver leagues [LMGR-C10] |
| Draft administration | Pause, configure timers, undo picks, reset, and pick on behalf of a team [LMGR-C11] |
| Keeper administration | Select keepers for a team; set custom keeper rounds [LMGR-C12] |
| Schedule administration | Edit matchups, assign byes, set home-field advantage [LMGR-C13] |
| Membership | Add, remove, and invite managers; reassign LM powers [LMGR-C14] |
| Auto Control (AI) | Hand a team to automated management [LMGR-C15] |
| League lifecycle | Make a league's pages viewable to non-members — which does **not** make it joinable [LMGR-C16] |
| League deletion | **Creator only**, and irreversible by anyone including ESPN [LMGR-C25] |

Many of these are **web-only**; the app exposes a reduced set [LMGR-C17].

## Lifecycle and timing

LM powers exist from league creation onward. Their reach narrows as lock points
pass, and the largest narrowing happens at the draft.

## Legality and enforcement

The LM's authority is social and administrative, and ESPN backs it explicitly:
in LM leagues the League Manager and the managers handle conduct, communication,
and fair-play issues themselves, with ESPN as a backstop rather than the first
resort [LMGR-C18].

ESPN retains platform-level enforcement regardless: account bans, team
cancellation, and expulsion from ESPN Fantasy games (`MECH-COND`) [LMGR-C19].

## Interactions

- Every LM power that changes scoring or standings interacts with `MECH-CORR`
  and `MECH-SCOR`, including the double-credit hazard from adjusting a score
  ESPN later corrects.
- The LM's ability to reverse a waiver claim is the only documented remedy for
  a claim that processed wrongly (`MECH-WAIV`).

## Failure behavior

Several LM actions are irreversible and are documented as such: resetting the
draft, resetting the schedule, and extending the trade deadline
[LMGR-C20]. Deleting a league is likewise terminal [LMGR-C16].

**Auto Control turns itself off** the moment the team's own manager makes any
change — a roster move, even a name change. It manages roster moves,
free-agent pickups, and waiver claims, but never trades [LMGR-C15].

## Edge cases

- Team-manager inactivity: in both league types, the commissioner (ESPN or the
  LM) may contact an inactive manager at the email on record and, if inactivity
  continues, reassign the team [LMGR-C21].
- Public visibility is partial: it exposes the League Office, Standings, Box
  Scores, and Team pages to anyone holding a direct link, while the team-manager
  list and message boards stay private regardless [LMGR-C26].
- Auto Control only becomes available once the league is full and has drafted
  [LMGR-C15].
- The LM can activate a locked player out of an IR slot only through a
  drop-and-re-add sequence, which briefly exposes the player (`MECH-IRIL`)
  [LMGR-C22].

## Evidence and unknowns

ESPN's League Manager Powers article describes prize-related duties —
investigating overall winners for collusion before awarding prizes, and
removing managers from a leaderboard. Those read as boilerplate shared with
ESPN's prize-bearing games rather than as mechanics of a private league, and no
prize mechanism was found in the Fantasy Football material
[LMGR-C23 · observed].

No source found states whether an LM can act on a team after the season ends,
or what happens to LM powers if the League Manager's account is closed
[LMGR-C24 · unresolved].

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| LMGR-C01 | documented | SRC-HC-360012530592, SRC-HC-46844252151572 | Three-party control split. |
| LMGR-C02 | documented | SRC-HC-360012530592 | LM as ultimate authority with final decisions. |
| LMGR-C03 | documented | SRC-HC-360012409752 | Lock points bind the LM. |
| LMGR-C04 | documented | SRC-HC-115003849751 | LM cannot change position eligibility. |
| LMGR-C05 | documented | SRC-HC-115003845711 | ESPN commissions Standard leagues. |
| LMGR-C06 | documented | SRC-HC-360012530592 | LM powers transferable; creator cannot be removed. |
| LMGR-C07 | documented | SRC-HC-4409019593108 | LM roster moves through LM Tools. |
| LMGR-C08 | documented | SRC-HC-47160137571988 | Score adjustment in LM H2H points leagues. |
| LMGR-C09 | documented | SRC-HC-360000036731, SRC-HC-115003850351 | Push-through, veto, and uphold authority. |
| LMGR-C10 | documented | SRC-HC-4407164936980 | Claim reversal and waiver-order editing. |
| LMGR-C11 | documented | SRC-HC-360000140711, SRC-HC-360000042692 | In-draft administration powers. |
| LMGR-C12 | documented | SRC-HC-360000070552, SRC-HC-15713607159060 | Keeper administration. |
| LMGR-C13 | documented | SRC-HC-115003914792, SRC-HC-115003850751 | Schedule administration. |
| LMGR-C14 | documented | SRC-HC-115003886632, SRC-HC-360000071172 | Membership management and LM reassignment. |
| LMGR-C15 | documented | SRC-HC-8181547483924 | Auto Control scope, preconditions, and self-disabling. |
| LMGR-C16 | documented | SRC-HC-47160849553940, SRC-HC-47147268858900 | Public visibility controls viewing only; LM leagues stay invite-only. League deletion is terminal. |
| LMGR-C17 | documented | SRC-HC-115003873831, SRC-HC-115003914792 | Web-only LM controls. |
| LMGR-C18 | documented | SRC-HC-115003845711 | LM leagues self-police with ESPN as backstop. |
| LMGR-C19 | documented | SRC-HC-115003845711, SRC-HC-115003927711 | ESPN retains platform-level sanctions. |
| LMGR-C20 | documented | SRC-HC-360000140991, SRC-HC-115003914792, SRC-HC-115003850331 | Irreversible LM actions. |
| LMGR-C21 | documented | SRC-HC-115003927771, SRC-HC-115003845711 | Inactivity contact and team reassignment. |
| LMGR-C22 | documented | SRC-HC-4409019593108 | Locked-IR activation workaround. |
| LMGR-C23 | observed | SRC-HC-360012530592 | Prize and leaderboard language appears to be cross-game boilerplate. |
| LMGR-C24 | unresolved | — | Post-season LM reach and orphaned-LM handling are unpublished. |
| LMGR-C25 | documented | SRC-HC-47147268858900 | Only the league creator may delete a league; deletion is irreversible by anyone including ESPN. |
| LMGR-C26 | documented | SRC-HC-47160849553940 | Public visibility exposes League Office, Standings, Box Scores, and Team pages; the manager list and message boards stay private. |
