# ADR 0048: Runtime write judgment belongs to the agent, not the write path

**Status:** Accepted; extends ADR 0045, narrows ADR 0040's write-path safety
list, rewrites `NFR-REL-003`, narrows `FR-WRITE-008` and `FR-CONTEXT-016`,
removes the verification read and pre-write revalidation from
`docs/testing-strategy.md` §4  
**Date:** August 20, 2026  
**Evidence:** `docs/research/espn-draft-strategy-writes.md` §3 and §8

## Context

ADR 0045 settled one instance of this question. It removed the pre-submit
conflict check, made ESPN's refusal the legality backstop, and recorded the
reason as judgment belonging in the turn rather than in a library.

Three documents still describe the opposite arrangement. `NFR-REL-003` requires
direct immediate pre-write revalidation of every write. `docs/testing-strategy.md`
§4 lists pre-write revalidation and the verification read as runtime behavior,
next to the global write disable and the dry-run, which genuinely are code.
`docs/architecture.md` §5.3 places a state reload and a verification read inside
the write flow, below the typed MCP request.

Two sessions then built what those documents imply, and both cut it after
looking at the surface. A pre-write gate on the draft flags was removed because
it prevented nothing: ESPN refuses a board write to a finished draft anyway, the
run has already done all its work by the time the gate is reached, and what the
gate bought was a tidier report. A reload-before-submit mechanism was removed
because no write this repository can build feeds its payload from reloaded
state, so the guarantee it advertised never bound anything.

The evidence points the same way. A verification read taken immediately after
each of fourteen accepted board writes agreed with that write's response every
time, on membership and on order, so a read after a success confirms what the
caller already holds. The case a read does resolve is the write that was
abandoned before any status arrived and turned out to have committed. That is
one outcome class, not every write.

## Decision

The deployed agent is the operator. The tool surface offers basic actions whose
results are legible, and the agent decides what to do next.

On the write path this means the code submits the one action it was invoked for
and classifies the answer. It does not reload before submitting, does not retry,
and does not take a verification read.

The classification must distinguish a refusal from an unacknowledged write and
from one that was never sent, because each implies a different next action and
only one of them makes resending safe. Naming the outcome is the code's job;
acting on it is the agent's.

Reconciling an unknown outcome is a move the agent makes when the outcome says
unknown. It is not a step that runs after every write.

`FR-WRITE-008` narrows. Where a payload carries state the write did not intend
to change, that state must come from a read taken for this submission. That is a
property of how the payload is built rather than a gate in front of every
submission, and it binds only the surfaces that behave that way.

## Consequences

- `NFR-REL-003` loses its clause requiring immediate pre-write revalidation of
  all writes. The freshness a workflow needs for its analysis is unchanged.
- `docs/testing-strategy.md` §4 keeps the dry-run, response classification, and
  the global write disable as runtime behavior, and drops the other two.
- The `docs/architecture.md` §5.3 flow loses its reload step, and the
  verification read moves out of the write path to the agent.
- `STR-SKILL-DRAFT-PREP` reconciles by fresh read where a write's outcome is
  unknown rather than after every write, and still never reads state out of a
  refusal.
- `NFR-REL-010` is unchanged. It already scopes to an unknown-outcome write and
  to reconciliation before retry, and says nothing about who performs it.
- Verifying a write with a follow-up read becomes a documentation change rather
  than an implementation.
- The outcome classes reach the agent through the ESPN Fantasy MCP adapter,
  which `docs/architecture.md` §3.3 already makes responsible for reporting
  typed unknown results. The integration raises and the adapter shapes.
  Returning the classes as values from the integration instead would give one
  package two error conventions, since its reads raise everywhere else.
- An agent that skips a reconciliation it should have made meets no deterministic
  barrier. This is the same exposure ADR 0045 accepted for legality, for the same
  reason: the alternative buys a guarantee on the common path by spending a call
  and a branch on every write, and it is wrong exactly where the situation is
  unusual.

## Rationale

An instruction the agent can skip is not a mechanism. Neither is a mechanism
that runs where nothing needed it, and the two removals above are what that
looks like in practice: both were built from the documents rather than from the
surface, both passed review as written, and both turned out to guard a case that
could not arise or could not be expressed.

Automating a decision the operator would make anyway has a cost on every
invocation and a benefit only where the operator would have been wrong. A
competent operator seeing a write time out already knows to check what happened.
What that operator needs is an instrument that says the write timed out rather
than that it failed, which is the classification this decision keeps in code.

The failure mode that argues for automation is an agent that reports success it
did not verify. That is real, and it is why the outcome classes are closed and
why an unacknowledged write cannot be spelled as a failure. It is not an
argument for taking the next action on the agent's behalf.

Over-refusal is the invisible failure here, as it is in ADR 0038. A write path
that reconciles constantly looks careful and produces no signal when its caution
was unnecessary, while a missed reconciliation is visible in the next read.

## Alternatives rejected

- **Take the verification read in code after every write.** The response body of
  an accepted write has been observed to equal stored state on the one
  characterized surface, so this spends a call on the common path to cover a
  case the outcome class already names. It also puts a second ESPN request
  inside an operation the agent invoked for one.
- **Keep pre-write revalidation as a universal mechanism.** Two sessions built
  it and removed it. Retaining the requirement means the next one builds it
  again.
- **Leave the documents as they are and treat this as an implementation
  preference.** The documents are what the next agent reads before writing code.
  Two have already spent a task each on machinery these three sections implied.
- **Decide the principle for every runtime behavior at once.** The write path is
  where the conflict is documented and where the evidence exists. Retries,
  pacing, and event delivery have their own records and are not revisited here.
