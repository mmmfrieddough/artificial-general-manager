# League-manager powers and the ESPN boundary (MECH-LMGR)

## Core mechanics

Three parties can change something about a league, and they are not
interchangeable:

| Party | Scope |
| --- | --- |
| **ESPN** | Owns Standard-league rules, the undroppable list, position eligibility, stat data, and the platform's lock schedule |
| **League Manager** | Owns everything configurable in an LM league, plus discretionary intervention in it |
| **Team manager** | Owns only their own roster, lineup, and transactions |

In an LM league the League Manager is described as **the ultimate authority**
over league business, trades, rule infractions, and disputes, with decisions
that are "final and irreversible", and the right to change the game and the
rules as the season progresses.

That authority is nonetheless **bounded by the platform in two ways**:

- A setting past its lock point cannot be changed by the LM either
  (`MECH-LSET`).
- Some things are simply not the LM's to set — most clearly, a player's
  position eligibility.

In a Standard league there is no League Manager at all: ESPN acts as
commissioner and is the first point of contact.

## Concepts and terminology

**LM Tools** is the commissioner console. The **league creator** is the person
who made the league; LM powers can be reassigned to another manager, but the
creator cannot be removed from the league and always keeps a place in it. A manager who receives LM powers does not receive all of them —
deleting the league stays with the creator.

## Controlling settings

Documented LM capabilities, beyond the settings catalog in `MECH-LSET`:

| Power | Detail |
| --- | --- |
| Roster moves | Add or drop players on any team through LM Tools |
| Score adjustment | Add or subtract points for a week in an H2H points league |
| Trade authority | Push a trade through, veto it, or uphold it regardless of the vote |
| Waiver authority | Reverse a claim; edit the waiver order in standard-waiver leagues |
| Draft administration | Pause, configure timers, undo picks, reset, and pick on behalf of a team |
| Keeper administration | Select keepers for a team; set custom keeper rounds |
| Schedule administration | Edit matchups, assign byes, set home-field advantage |
| Membership | Add, remove, and invite managers; reassign LM powers |
| Auto Control (AI) | Hand a team to automated management |
| League lifecycle | Make a league's pages viewable to non-members — which does **not** make it joinable |
| League deletion | **Creator only**, and irreversible by anyone including ESPN |

Many of these are **web-only**; the app exposes a reduced set.

## Lifecycle and timing

LM powers exist from league creation onward. Their reach narrows as lock points
pass, and the largest narrowing happens at the draft.

## Legality and enforcement

The LM's authority is social and administrative, and ESPN backs it explicitly:
in LM leagues the League Manager and the managers handle conduct, communication,
and fair-play issues themselves, with ESPN as a backstop rather than the first
resort.

ESPN retains platform-level enforcement regardless: account bans, team
cancellation, and expulsion from ESPN Fantasy games (`MECH-COND`).

## Interactions

- Every LM power that changes scoring or standings interacts with `MECH-CORR`
  and `MECH-SCOR`, including the double-credit hazard from adjusting a score
  ESPN later corrects.
- The LM's ability to reverse a waiver claim is the only documented remedy for
  a claim that processed wrongly (`MECH-WAIV`).

## Failure behavior

Several LM actions are irreversible and are documented as such: resetting the
draft, resetting the schedule, and extending the trade deadline. Deleting a league is likewise terminal.

**Auto Control turns itself off** the moment the team's own manager makes any
change — a roster move, even a name change. It manages roster moves,
free-agent pickups, and waiver claims, but never trades.

## Edge cases

- Team-manager inactivity: in both league types, the commissioner (ESPN or the
  LM) may contact an inactive manager at the email on record and, if inactivity
  continues, reassign the team.
- Public visibility is partial: it exposes the League Office, Standings, Box
  Scores, and Team pages to anyone holding a direct link, while the team-manager
  list and message boards stay private regardless.
- Auto Control only becomes available once the league is full and has drafted.
- The LM can activate a locked player out of an IR slot only through a
  drop-and-re-add sequence, which briefly exposes the player (`MECH-IRIL`).
