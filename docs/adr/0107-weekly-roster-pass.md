# ADR 0107: The weekly roster pass composes skills that also run alone, and its only state is the claims pending at ESPN

**Status:** Accepted; amended by ADR 0123
**Date:** October 17, 2026
**Amends:** [ADR 0082](0082-jobs-timed-from-published-instants.md)

## Context

ADR 0082 fixed the week's checks around its waiver run, and the weekly plan job
carried a one-line instruction with no skill behind it. The planned
`waiver_review` skill never shipped, and #520 dropped a planned weekly plan
skill because its stored plan had no reader.

Four Tuesdays of an installation's conversations showed how the work actually
goes. The owner ran a staged process of their own in the evening: the best
lineup from the roster and every obtainable player, the injury branches, the
kicker and defense, the bench, acquire and drop lists, contention, fallbacks,
and the final list. The noon plan was never where decisions were made, claim
lists worked out in prose had coverage holes that only the owner's scenario
questions caught, and the checks before the run either stayed silent or
collided with the owner's session.

## Decision

**`weekly_roster` composes three skills, each of which also runs on its own:**
`week_targets` finds who the team needs for the best projected lineup this week,
`bench_review` fills the remaining slots by future value, and `acquisition`
turns the target roster into claims. A skill run inside another returns its
findings to it, and the outer skill owns the one message and the one approval,
which covers the claims and the plan for after the run. `acquisition` replaces
the planned `waiver_review`.

**The pass runs unattended at the weekly plan job and at both checks before
each waiver run**, and the owner can run the whole pass or any part of it. It stays
quiet when its conclusion matches the claims already pending.

**The claims pending at ESPN are the pass's only persisted state.** Each run
computes a fresh result and compares it with them, treating a reorder among
near-equal claims as the same conclusion. Follow-ups planned for
after the run are approvals for later (ADR 0101), which already persist. No plan
is stored for a later turn to read, so the objection behind #520 does not apply.

**The checks before a run are the same pass, with no separate recheck.** A
waiver run happens most nights, and on most of them a check is the first look at
the players clearing then; only on the night of the week's main run does it find
claims the weekly plan filed.

**The check after a run is a skill of its own, `waiver_results`.** Claims a run
grants wake nothing (ADR 0089), so this check is the only way the results are
seen. Its work is different: it carries out a plan already approved rather than
deciding what to acquire, and the pass before the run has already weighed every
player who cleared. While the plan for after the run is still recorded, it reads
the result, fills a chain that came up empty while the pool is first come, first
served, carries out the approved follow-ups, says each write it makes, and
otherwise speaks only when the outcome differs from the plan.

**Two deterministic tools carry the math:** the best lineup from the roster and
the available pool this week, which also gives each target's fallbacks, and
claim compilation for the next waiver run. The second reopens what #489
dropped: its premise that a run takes two or three claims no longer holds, since
the owner's lists ran 8 to 15, and how one run settles several claims is now
observed (`MECH-WAIV`). Its rules cannot produce the holes the owner's questions
found, so no simulation checks the list. Filing stays with the agent, which
reads what is pending, questions what it did not plan, and edits it to match.

## Consequences

- Five skills replace one planned skill and the bare instructions the weekly plan
  and waiver jobs carried.
- The other triggers, the weekend preparation, the lineup checks, trade search
  and the event wakes, are not yet mapped onto these skills, and whether every
  midweek run needs its own waiver jobs is still open.
- A later check can only say what changed in its conclusion, not what moved in
  the inputs since the plan, because the inputs are not stored.
- A full pass runs at both checks before every run, which costs more turns than a
  lighter check would on a quiet night.
