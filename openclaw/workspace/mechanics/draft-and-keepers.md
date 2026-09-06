# Drafts, draft order, and keepers (MECH-DRFT)

## Core mechanics

The draft fills every roster slot on every team and is the hard boundary of
league configuration: most settings lock when it starts (`MECH-LSET`).

Four draft methods exist; Standard leagues offer the first two:

| Method | Shape |
| --- | --- |
| Live snake | Round order reverses each round — 1-10, 10-1, 1-10 |
| Salary cap | Nomination and competing offers against a per-team budget |
| Autopick | The system drafts for everyone from saved lists on a schedule |
| Offline | Managers draft elsewhere; the LM types in the results |

The draft outcome sets the initial waiver order: inverse of the snake draft
order, or most unspent budget first after a salary-cap draft, where a tie goes
to the team that completed its roster first (`MECH-WAIV`).

A **draft list** (pre-ranking) is the ordered player list the system uses when
autopicking for a manager, whether by design or because the manager is absent
or disconnected. With no list saved, ESPN's default rankings are
used. ESPN publishes three different deadlines for editing it —
midnight the day before, one hour before, and until the draft is held
[contradictory].

**Keepers** are players retained from the previous season rather than
redrafted, and they exist only in LM leagues. Keeper rounds are
non-snake even inside a snake draft, so with two keepers rounds 1 and 2 both
run in draft order before snaking resumes. Selections lock at a date
the LM sets, defaulting to one hour before the draft, and only the LM can
change a selection afterwards,.

**Resetting a draft is irreversible, and it restarts the season at the week of
the reset rather than at week 1** — a reset after week 3 makes the season begin
at week 4 with weeks 1 to 3 erased.

## Concepts and terminology

**Autopick** is the system drafting on a manager's behalf. **Auto-offer** is
its salary-cap equivalent, bidding up to a randomly determined share of a
player's preset salary limit. The **player queue** is an in-draft
shortlist; queued players are taken first when autopick fires.
**Keepers** are players retained from the previous season instead of being
redrafted.

## Controlling settings

| Setting | Notes | Lock point |
| --- | --- | --- |
| Draft type | Snake, salary cap, autopick, or offline | Draft |
| Draft date and time | Chosen from available slots | Draft |
| Draft order | Manually set by the LM, or random | Draft |
| Seconds per pick | Default 30, adjustable in 5-second increments | Draft |
| Draft pick trading | Requires a manually set draft order | Draft |
| Current-season keeper rules | Count and lock date | Draft |
| Next-season keeper rules | — | Never locks |
| Reset draft | Undoes the whole draft | End of season |

An unset draft order is randomly determined one hour before the draft.

## Lifecycle and timing

Deadlines cluster around the hour before the draft:

- LM leagues must be full **at least 61 minutes** before the scheduled draft;
  a league not full at 60 minutes is reset and must be rescheduled.
- Draft settings, including rescheduling, are editable until **one hour**
  before a live draft.
- Autopick-draft settings are editable until **2:59 a.m. ET** on the draft day.
- Offline-draft settings are editable until the LM begins entering results.
- Managers may enter a live draft from **one hour** before the start.
- Keeper lock defaults to one hour before the draft and is LM-adjustable until
  the draft room opens.

Draft-list edit deadlines are stated three different ways across ESPN's
articles — midnight the day before, one hour before, and "until the team's
draft is held" [contradictory]. The earliest of the three is
midnight the day before; the latest is the draft itself.

## Legality and enforcement

Autopick respects roster legality: each pick must fit an open slot and must not
exceed position limits.

In a salary-cap draft a team must retain at least $1 per unfilled roster slot,
so the maximum offer shrinks as the roster fills; the app greys out the offer
buttons once that ceiling is reached. Unspent budget does not carry
into the season and confers no advantage.

## Interactions

- Keeper selections interact with pick trading: in keeper leagues, pick trades
  must happen before the keeper deadline, and a trade conveys a **round**, not
  a specific pick — so an LM reordering the draft changes what was traded for.
- Keeper rounds are **non-snake**, even in a snake draft: with two keepers,
  rounds 1 and 2 run 1-10, 1-10, and snaking resumes in round 3.

## Failure behavior

- A league that is not full does not convert to draft mode. Standard-league
  drafts in the lobby are pushed back in five-minute increments until the
  league fills, and ESPN may merge two five-team leagues at its discretion.
- A disconnected manager is placed on autopick, or auto-offer in a salary-cap
  draft.
- **Resetting a draft is unrecoverable, and it restarts the season from the
  week of the reset rather than from week 1.** A reset after week 3 makes the
  season begin at week 4 with weeks 1 to 3 erased.
- Undoing a single pick undoes every pick made after it.

## Edge cases

- Trading for more picks than there are rounds ends that team's draft early at
  its roster maximum; trading away picks without replacement leaves empty slots
  to fill from free agency after the draft.
- Disabling pick trading returns all traded picks to their original teams while
  leaving any players traded alongside them where they are; the LM must move
  those back by hand.
- In salary-cap drafts, failing to nominate within 30 seconds auto-nominates
  the top queued player, or else the highest-salary player available; the
  default opening offer is $1, and offers inside the last 10 seconds reset the
  clock to 10 seconds.
- Keeper salaries exist only in salary-cap leagues, carry a $1 minimum, and
  must leave each team able to fill a full roster.
- Custom keeper rounds require a snake or autopick draft and a manually set
  draft order; changing the draft order afterwards reverts the selections.
- The LM may select keepers on another team's behalf, and after the keeper lock
  passes only the LM can change a selection.
