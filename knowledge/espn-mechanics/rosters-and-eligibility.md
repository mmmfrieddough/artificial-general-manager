---
id: MECH-ROST
title: Rosters, slots, position eligibility, and limits
topics: [rosters, slots, eligibility, position-limits, flex, idp]
applicability: ESPN Fantasy Football; custom slots apply to LM leagues
season: 2026
last_verified: 2026-12-18
evidence:
  - SRC-HC-115003847311
  - SRC-HC-115003849751
  - SRC-HC-115003850391
  - SRC-HC-115003862972
  - SRC-HC-115003902651
  - SRC-HC-115003927611
  - SRC-HC-115003939192
  - SRC-HC-115003939432
  - SRC-HC-360000036711
  - SRC-HC-360012409752
  - SRC-HC-4407164936980
  - SRC-OBS-BENCH-20261215
  - SRC-OBS-CLIENTSTATS-20260901
  - SRC-OBS-DEFAULTS-20260901
  - SRC-OBS-LEAGUE-20260901
  - SRC-OBS-POSLIMITS-20261215
  - SRC-OBS-SLOTS-20261202
  - SRC-OBS-TRADEDROPS-20261218
---

# Rosters, slots, position eligibility, and limits

## Core mechanics

A roster is a set of **slots**, not a list of players. Each slot admits a
defined set of positions, and a player may occupy a slot only if eligible for
it [ROST-C01].

Two distinct constraints are easy to conflate:

- **Slot eligibility** decides whether a player may be placed in a given slot.
  It follows the player's positions.
- **Position limits** cap how many players of a position a roster may hold at
  all, and they count only the player's **primary** position — the first one
  listed — whatever slot the manager has in mind [ROST-C02]. A player in an IR
  slot is not counted [ROST-C22 · observed].

ESPN judges every move on the roster it would leave, at every position. A
League Manager may lower a limit below what a team holds, and the team keeps
its players, but until that position is back within the limit ESPN refuses the
team any move that leaves it over, lineup changes and drops at other positions
included [ROST-C23 · observed].

Offensive slots and their maximum starter counts [ROST-C03]:

| Slot | Admits | Max starters |
| --- | --- | --- |
| QB | Quarterbacks | 6 |
| TQB | All quarterbacks of one NFL team, scored together | 4 |
| RB | Running backs, fullbacks included | 8 |
| WR | Wide receivers | 10 |
| TE | Tight ends | 5 |
| RB/WR | RB or WR | 5 |
| WR/TE | WR or TE | 5 |
| FLEX | RB, WR, or TE | no maximum |
| OP | Any offensive slot | 15 |

Defensive and team slots [ROST-C04]: `DT`, `DE`, `LB`, `CB`, `S` at 5 starters
each; `DB` (CB or S) at 6; `DP` (any defensive slot) at 15; `D/ST` at 4.

`K` admits kickers only and takes a starter count like any other slot
[ROST-C18 · observed].

A league using individual quarterbacks cannot also use TQB. A Team QB may only
occupy the TQB slot and never the OP utility slot, while individual
quarterbacks may fill both QB and OP [ROST-C05].

Position eligibility comes from the NFL, ESPN may override it, and the
**League Manager cannot change it** [ROST-C06]. Once the season begins a
player's primary position is fixed, but ESPN may grant additional eligibility
during the season [ROST-C07].

## Concepts and terminology

A **starter** occupies an active slot and scores for the team; a player on the
**bench** does not. **Max on roster** is a position's limit: the most players
of that position the roster may hold, distinct from how many start.

## Controlling settings

The LM chooses the slots in use, the number of starters at each, and the
maximum roster count for each position [ROST-C08]. Roster slot composition locks at the
draft; positional limits and game-start limits never lock, and changing a limit
affects previous scoring accordingly [ROST-C09]. Bench and IR slot counts may
be increased in season but never decreased [ROST-C10].

The default Standard-league roster is sixteen players: nine starting slots and
seven bench slots [ROST-C11]. The bench's slot count does not cap it: a
starting slot can be left empty and its player benched instead, so the bench
can hold more players than its slot count, up to the roster's total
[ROST-C21 · observed].

## Lifecycle and timing

Slot composition is set before the draft and is fixed for the season. ESPN
can add eligibility during the season; read a player's current eligibility from
league state rather than relying on an earlier value [ROST-C19 · unresolved]. The
LM cannot change eligibility either way [ROST-C06].

## Legality and enforcement

The platform rejects a lineup or transaction that violates slot eligibility or
a position limit; it does not accept and flag it. A move into an ineligible
slot returns an error [ROST-C12]. An add, a claim, or a trade that would leave
a position over its limit is refused unless the same move drops a player of
that primary position; a drop at another position does not count
[ROST-C13 · observed]. A team over a limit comes back within it only all at
once: by dropping enough players there in one move, since a drop that only
narrows the excess is refused, or by moving an eligible one into an IR slot
[ROST-C23 · observed].

## Interactions

- Acquisitions blocked by position limits are in `MECH-WAIV`. The same rule
  governs trades, where each side is judged on the roster it would be left
  with and a drop at the position may ride in the proposal or the
  acceptance; see `MECH-TRAD` [ROST-C13 · observed].
- IR and IL slots are roster slots with their own eligibility rule; see
  `MECH-IRIL`.
- Lineup movement between slots is `MECH-LINE`.

## Failure behavior

An oversized league can exhaust a position. For example, an
18-team league starting two quarterbacks needs 36 starting NFL quarterbacks and
only 32 NFL teams exist. High per-slot maximums in a large league likewise let
teams hoard a position out of free agency [ROST-C14]. These are configuration
consequences the platform permits rather than prevents.

## Edge cases

- A two-way player (for example WR/CB) is placed in his primary slot when
  drafted and elsewhere only once those slots are full [ROST-C15].
- That same player accrues statistics on both sides of the ball. With IDP
  scoring he scores from both whatever slot he occupies. Without it he scores
  from offensive plays only, **except** where a defensive or special-teams
  statistic falls into the league's Miscellaneous categories, which counts
  toward his total without appearing in the box score's itemized breakdown
  [ROST-C16].
- Fullbacks are running backs for slot purposes [ROST-C03].

## Evidence and unknowns

ESPN's position-eligibility article illustrates multi-position handling with one
named current player. That example is a current-season roster fact rather than a
mechanic, so the rule is recorded here and the player is not: naming him would
put a datum with a one-season shelf life into a document whose refresh cycle is
annual.

The rule for gaining eligibility during a season is stated only as ESPN acting
"if circumstances warrant it". No threshold — games at a position, snaps, or
otherwise — is published [ROST-C17 · unresolved].

ESPN publishes a maximum starter count for every slot in the two tables above
except the kicker's, which it publishes nowhere. In a test league not yet
drafted, the kicker slots, like the D/ST, tight end and quarterback slots, were
capped by the league's position limit for the position before any published
maximum, 3 kickers by default; with the kicker limit raised to 30, 16 kicker
slots were accepted. In a drafted league, adding kicker or tight end slots was
refused [ROST-C20 · observed].

The limits are kept per position, keyed by each player's default position id
with `-1` for no limit. ESPN's Roster Settings article sets a maximum "for each
slot" while its waiver and trade articles cap the players "at a given
position", and the read and every refusal are per position (C-14). In a test
league on December 15, 2026, a running back limit lowered below two teams'
holdings was accepted and moved nobody, and those teams were then refused a
trade of receivers, a lineup swap and a drop of a receiver until each dropped a
running back; a team whose fifth running back sat in its IR slot made a trade
and a lineup move that counting him would have barred; and trades and claims
were refused unless the same move dropped a player of the position
[ROST-C13, ROST-C22, ROST-C23 · observed]. A receiver eligible at cornerback was
added with every other position capped at zero [ROST-C02 · observed]. Autopick
against a limit was not tried.

| Claim | State | Sources | Note |
| --- | --- | --- | --- |
| ROST-C01 | documented | SRC-HC-115003939432, SRC-HC-115003902651 | Rosters are slots with defined admissible positions. |
| ROST-C02 | observed | SRC-HC-4407164936980, SRC-HC-360000036711, SRC-OBS-POSLIMITS-20261215 | Position limits count the primary position only; a receiver eligible at cornerback was added with every other position capped at zero. |
| ROST-C03 | documented | SRC-HC-115003939432 | Offensive slots and maximum starters. |
| ROST-C04 | documented | SRC-HC-115003939192 | Defensive and team slots and maximum starters. |
| ROST-C05 | documented | SRC-HC-115003939432 | TQB excludes individual QB; TQB barred from OP. |
| ROST-C06 | documented | SRC-HC-115003849751 | Eligibility comes from the NFL; ESPN may override; the LM cannot. |
| ROST-C07 | documented | SRC-HC-115003849751 | Primary position fixed in season; additional eligibility may be granted. |
| ROST-C08 | documented | SRC-HC-115003902651 | LM sets slots, starters, and roster maximums; the maximum is kept per position (C-14). |
| ROST-C09 | documented | SRC-HC-360012409752 | Slot composition locks at draft; limits never lock and act retroactively. |
| ROST-C10 | documented | SRC-HC-360012409752 | Bench and IR counts may increase, never decrease. |
| ROST-C11 | documented | SRC-HC-115003927611 | Standard-league default of 9 starters and 7 bench. |
| ROST-C12 | documented | SRC-HC-115003847311 | Ineligible slot moves return an error. |
| ROST-C13 | observed | SRC-HC-115003850391, SRC-OBS-POSLIMITS-20261215, SRC-OBS-TRADEDROPS-20261218 | Trades, adds and claims over a limit are refused unless the same move drops a player of the position; a trade's acceptance counts its own drop. |
| ROST-C14 | documented | SRC-HC-115003902651 | Player-supply and hoarding consequences of roster settings. |
| ROST-C15 | documented | SRC-HC-115003849751 | Stated for the one two-way player ESPN works through, not as a general rule. |
| ROST-C16 | documented | SRC-HC-115003849751 | Without IDP only Miscellaneous-category defensive stats carry; counted in total, absent from breakdown. |
| ROST-C17 | unresolved | SRC-HC-115003849751 | No published threshold for gaining in-season eligibility. |
| ROST-C19 | unresolved | SRC-HC-115003849751 | Whether ESPN can narrow a player's eligibility mid-season is unaddressed; only widening is documented. |
| ROST-C18 | observed | SRC-HC-115003939432, SRC-HC-115003939192, SRC-HC-115003862972, SRC-OBS-CLIENTSTATS-20260901, SRC-OBS-DEFAULTS-20260901, SRC-OBS-LEAGUE-20260901 | The kicker slot admits kickers, takes a starter count, and its position takes a roster limit; only the articles omit it. |
| ROST-C20 | observed | SRC-HC-115003939432, SRC-HC-115003939192, SRC-OBS-SLOTS-20261202 | K, D/ST, TE and QB slot counts stopped at the position limit; K reached 16 with its limit raised; K and TE slot changes were refused after the draft. |
| ROST-C21 | observed | SRC-OBS-BENCH-20261215 | Ten players in the bench slot against seven bench slots, with three starting slots empty and sixteen players outside the IR slot. |
| ROST-C22 | observed | SRC-OBS-POSLIMITS-20261215 | A player in an IR slot is not counted toward his position's limit. |
| ROST-C23 | observed | SRC-HC-360012409752, SRC-OBS-POSLIMITS-20261215 | A move is judged on the whole roster it leaves; a limit lowered below a team's holding is accepted and refuses the team every move that leaves it over, until drops in one move or a move into an IR slot bring it back within. |
