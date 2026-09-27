# ADR 0029: One declared reconciliation tick owns schedule correctness

**Status:** Accepted; cadence default amended by ADR 0039; the declared entry
is made the heartbeat cadence by ADR 0047, and a recurring job the plugin
converges by ADR 0080  
**Date:** July 31, 2026  
**Amends:** ADR 0016

## Context

ADR 0016 placed job reconciliation inside the primary weekly plan and added a
separate liveness mechanism to detect and restore a missing or overdue planner.

That arrangement is circular. The mechanism that repairs the schedule is itself
one of the scheduled jobs that can go missing, so a second mechanism exists
only to catch the first one failing. It also left unresolved what creates the
liveness mechanism, which becomes a bootstrap problem on a fresh installation:
nothing exists, and the thing that would create the first job is the thing
being created.

Recovery latency was a second problem. With reconciliation owned by a weekly
job, a lost decision-timed one-shot could go unnoticed for up to a week.

## Decision

Declare exactly one scheduling entry in configuration: a recurring
**reconciliation tick**, originally defaulting to daily and moved to every six
hours by ADR 0039. It is the only job that exists by configuration rather than
derivation, and it owns schedule correctness.

The tick:

- derives which baseline-purpose jobs should exist from the version-controlled
  purpose catalog, deadline-relative constraints, and current phase and league
  rules;
- creates missing baseline jobs and retires expired or duplicate owned jobs;
- preserves still-useful agent-created jobs it did not create;
- never mutates unowned jobs;
- invokes anything overdue; and
- performs no fantasy strategy of its own.

The line that keeps it structural: the tick reconciles **baseline purposes**
through mechanical derivation from declared policy and current state. It does
not invent strategic jobs such as rechecking a specific questionable player at
a specific hour. For agent-created jobs beyond the catalog its rule is
preserve, never recreate.

The tick is **not agent-modifiable**. Its entire value is being true regardless
of agent behavior, so an agent able to move or remove it would leave no floor
beneath the schedule. Changing it is an owner configuration change.

Declaring it does not violate ADR 0016's prohibition on version-controlling a
manifest of concrete jobs. The tick carries no league, season, phase, or
scoring-period binding. It is an installation invariant, not a fantasy job.

Its scheduled time is deliberately arbitrary. Because the tick performs no
time-sensitive work, its hour does not need to be correct — a default of early
morning in the host's configured timezone is sufficient, and the host timezone
is existing declared configuration rather than owner input. Cadence is a
configuration value, tunable without redesign. ADR 0039 exercises that knob and
moves the default from daily to every six hours, because the tick is also the
deepest available proof that the agent path executes at all.

Consequently:

- `planner-liveness` is removed from the baseline purpose catalog. Nothing
  needs to watch the planner, because the job that runs it is declared.
- The primary weekly plan no longer reconciles owned jobs and no longer
  ensures its own next run. It becomes one reconciled baseline job among
  others, responsible for planning and for creating strategic decision-timed
  one-shots.

Anything with real timing requirements becomes a baseline purpose with derived
timing, never tick logic. The moment the tick performs fantasy work it acquires
timing requirements, and the reason its hardcoded hour is safe disappears.

The ADR 0028 setup skill completes by invoking **the tick's own reconciliation
procedure**, not a setup-specific variant and not the weekly plan directly.
One implementation serves both the recurring tick and setup completion, so the
two cannot diverge. On a fresh mid-season installation this builds the whole
schedule immediately and invokes the weekly plan because it is due, leaving no
idle gap.

## Consequences

- Schedule correctness has one owner, one implementation, and no circularity.
- Nothing needs bootstrapping: the declared entry exists from deployment, and
  a never-created job is indistinguishable from a lost one.
- A lost one-shot is detected within one tick instead of up to a week.
- The weekly plan is simpler, holding only planning responsibilities.
- One cheap job runs on each tick even when nothing is due; the existing phase
  guard keeps out-of-season ticks inexpensive.
- A one-shot lost between ticks may still miss its specific deadline. ADR 0016
  already accepts that class of miss given independent reconciliation, and
  raising the cadence is a configuration change — which ADR 0039 makes for a
  monitoring reason, shortening this gap as a side effect.

## Reconsideration triggers

Revisit this decision if:

- missed one-shot deadlines between ticks prove materially costly, which is a
  cadence change before it is a design change;
- baseline-purpose derivation turns out to require judgment that cannot be
  expressed as mechanical derivation from declared policy;
- the declared entry proves insufficient to guarantee execution, for example
  through a scheduler that silently drops configured jobs; or
- reconciliation and planning turn out to need the same expensive current-state
  establishment, making their separation wasteful.

## Alternatives rejected

- Reconciliation inside the weekly plan with a liveness watchdog. Circular,
  and it leaves the watchdog's own creation unresolved.
- A tick that only verifies the planner exists. Special-casing one baseline
  job is arbitrary once the tick can verify any of them, and it retains the
  slow recovery path for everything else.
- A tick that also performs daily fantasy work. That gives it timing
  requirements and forfeits the property that makes a hardcoded time safe. A
  daily functional check belongs in the purpose catalog instead.
- An agent-adjustable tick time. It would remove the floor it exists to
  provide.
- A separate host timer or daemon. It adds a moving part outside the agent to
  do what one declared scheduler entry already does.
- A one-time bootstrap task at setup. It would fail permanently if setup were
  interrupted, where a recurring tick simply retries.
