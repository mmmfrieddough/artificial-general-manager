# Conduct guidance and enforcement boundaries (MECH-COND)

## Core mechanics

Conduct rules are **guidance backed by sanctions**, not platform constraints.
Almost nothing here is mechanically prevented: the platform will let a manager
make a lopsided trade, tank a matchup, or dump a roster. What follows is
punishment after the fact, applied by people [inferred].

Distinguishing the two is the whole point of this module. A thing ESPN
*enforces* fails with an error; a thing ESPN *prohibits* succeeds and may cost
the manager their team.

ESPN's prohibited conduct:

| Category | Rule | Documented sanction |
| --- | --- | --- |
| Multiple teams | One person may not control more than one team in a league | Team cancellation and expulsion |
| Collusion | Moves benefiting another team without improving one's own, including one-sided trades and dropping a player for another team to claim | Team cancellation and a ban from future ESPN Fantasy games |
| Impeding | Tanking to deny an opponent a playoff berth; cycling players through free agency to make them unavailable | Grounds for expulsion |
| Roster dumping | Dumping players into the pool to undermine the league | May be expelled |
| Manager interaction | Threats and obscenities toward other managers | Warning, or permanent ban from ESPN and Disney sites |
| Offensive language | Derogatory posts, league names, or team names, anywhere in the product | Zero tolerance; ban |
| Inactivity | Extended inactivity | Contact, then reassignment of the team |

**The three that constrain ordinary play** are collusion, impeding, and roster
dumping. Each targets an action that would otherwise look like a legal
transaction, and each is judged by intent rather than by shape.

## Concepts and terminology

**Collusion** is defined by motive: acting to benefit another team without
trying to improve one's own position. **Impeding** is acting to
worsen another team's position rather than to improve one's own.
**Roster dumping** is discarding one's own roster to the pool.

The common thread: a transaction is suspect when its explanation lies in
someone else's outcome rather than one's own.

## Controlling settings

Conduct rules are not settings and cannot be turned off. Two settings touch the
same ground mechanically:

- The **Undroppable Players List** blocks the drop-for-a-friend pattern
  directly; ESPN names that exact scenario as its rationale. An LM league may
  disable it (`MECH-WAIV`).
- **Trade review and veto** exist "in order to prevent collusion", and
  Standard-league members are *expected* to veto unfair or collusive trades
  (`MECH-TRAD`).

## Lifecycle and timing

Reporting and adjudication follow the league type:

- **Standard league** — ESPN is the commissioner and the first point of
  contact.
- **LM league** — the League Manager handles day-to-day conduct, communication,
  and fair play; ESPN is a backstop.

Inactivity has a defined escalation: notification to the email on record, then
reassignment of the team if inactivity continues.

## Legality and enforcement

Sanctions ESPN documents: team cancellation, expulsion from the league, a ban
from future ESPN Fantasy games, and a ban from ESPN or Disney sites entirely.
Threat-bearing violations may be referred to authorities.

Nothing in this module is applied automatically. Every sanction listed requires
a person to act.

## Interactions

- Veto mechanics, thresholds, and LM override are `MECH-TRAD`.
- The undroppable list's mechanical behavior is `MECH-WAIV`.
- Team reassignment for inactivity is an LM/ESPN power in `MECH-LMGR`.

## Failure behavior

The gap between the rules and their enforcement is the operative fact. A
collusive trade that no one vetoes simply completes. A tanked lineup scores
what it scores. Conduct rules describe what may be punished, never what will be
blocked.

## Edge cases

- ESPN advises a manager who has given up on the season to keep fielding the
  most competitive lineup they can, framing that as league integrity rather
  than as a rule.
- The rule against controlling multiple teams admits shared accounts: two
  people sharing one account may each control a team, provided neither controls
  both.
- A team with several co-managers still casts a single trade vote
  (`MECH-TRAD`).
