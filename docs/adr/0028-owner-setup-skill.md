# ADR 0028: One resumable owner-setup skill covering connection and a minimal knowledge pass

**Status:** Accepted  
**Date:** July 31, 2026  
**Amends:** ADR 0016 and ADR 0022  
**Amended by:** [ADR 0102](0102-espn-cookies-outside-the-transcript.md)

## Context

Initial setup was referenced as a dependency by several open items without
ever being designed. `OQ-SCHED-01` sourced weekly times from onboarding,
`OQ-TRADE-CHALLENGE-01` called itself an onboarding preference, and
`OQ-STATE-04` made memory budgets depend on seed output from an interview that
did not exist.

ADR 0022 already defines ESPN connection as an owner-only Telegram
conversation using narrow connection tools. What was missing is everything
after connection: how owner and league knowledge is gathered, and what
qualifies as owner input at all.

Examining the presumed interview topics removed most of them. Notification
policy is a product decision rather than owner information. Risk posture is a
response to standings and playoff position, not a taste. Manager skill is
derivable from observable behavior. Scheduling times are readable from league
settings or computable from the game schedule. Protected players, targets,
avoidances, and owner affinities were removed from the product entirely.

The recurring test is that anything derivable from state the system can read
or compute is not owner input. Applied honestly, very little survives.

## Decision

Provide one skill covering both phases of setup, with ESPN connection first so
that the knowledge phase is driven by real league data rather than an
open-ended questionnaire. Reading the league lets the agent enumerate actual
managers by name, observe real settings, and structurally avoid soliciting
anything ESPN already supplies.

The skill carries a **coverage list**, not a question script. It specifies what
must be covered and leaves phrasing to the conversation, consistent with how
other skills specify procedure without dictating wording.

The coverage list is:

1. **ESPN connection** under ADR 0022: league ID, `SWID`, `espn_s2`, league and
   team verification, recorded identity.
2. **Manager knowledge**, iterated over managers enumerated from the league,
   limited to what league data cannot supply: stated intent, self-reported
   habits, known allegiance, or first-season status.
3. **League conventions ESPN does not model**, including social norms,
   commissioner practice, and keeper handling absent from settings.
4. **Weekly trade challenge**, on or off.

Nothing else is owner input. Notification policy, explanation defaults, risk
posture, lineup checkpoint policy, and the trade-challenge satisfaction rule
are repository decisions. Waiver windows, trade deadline, scoring periods, and
checkpoint times are read or computed. Owner affinities, manager ratings, and
protected players are excluded from the product and are therefore absent from
the coverage list; the skill omits the topics rather than prohibiting them, so
that no prompt introduces a capability that does not exist.

**Resumption requires no state tracking.** The memory files and connection
status are themselves the progress record. Re-invoking the skill walks the
coverage list, checks what is already recorded, and asks only about gaps.
Interruption is therefore a non-event, and the initial pass and later additions
are the same operation rather than two mechanisms.

Two properties make that work:

- **Record explicit negatives.** "Owner reports no league conventions beyond
  ESPN settings" is a real entry. Without it the agent re-asks indefinitely,
  and the negative is independently useful later.
- **The skill is not the only capture path.** It is a prompted first pass, not
  a gate. Ordinary conversation continues to capture qualifying information
  under the normal memory policy, and the agent may surface a specific gap when
  it becomes relevant rather than pressing the owner to finish a wizard.

Setup is never a precondition for correct operation. Every workflow must remain
correct with both memory files empty and with only the ESPN connection present.

## Consequences

- Setup has one entry point and one mechanism for initial and later input.
- The knowledge phase is small, which is the intended result of excluding
  everything derivable.
- `OQ-SCHED-01` becomes an evidence question about which fields ESPN exposes
  rather than an owner question, amending ADR 0016 only by confirming its
  runtime-derivation principle applies to onboarding as well.
- `OQ-TRADE-CHALLENGE-01` closes: the satisfaction rule is a repository
  default and only the on/off switch is interviewed.
- Memory budgets can be measured once this skill first runs, unblocking
  `OQ-STATE-04`.
- A partially completed pass leaves a functioning installation.

## Reconsideration triggers

Revisit this decision if:

- the coverage list grows enough that a free-flowing conversation stops
  covering it reliably;
- gap detection by inspecting existing entries proves unreliable and genuine
  completion state becomes necessary;
- owners routinely abandon the pass midway and never return through ordinary
  conversation; or
- a scheduling or notification field turns out not to be readable or
  computable, making it genuine owner input after all.

## Alternatives rejected

- A rigid question script. It produces worse answers than a guided
  conversation and does not fit how other skills specify procedure.
- Separate completion or resume state. The memory files already record
  progress, and a second record could disagree with them.
- Running the knowledge phase before ESPN connection. Without league data the
  questions are open-ended, and nothing structurally prevents recording facts
  the API already supplies.
- Interviewing notification thresholds, explanation verbosity, or risk
  posture. The first two are better learned from real output than guessed in
  advance, and the third is derivable from game state.
- Treating setup as a precondition for operation.
