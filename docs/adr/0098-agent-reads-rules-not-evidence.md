# ADR 0098: The agent reads the handbook's rules, not how they were established

**Status:** Accepted; amends ADR 0065
**Date:** October 14, 2026

## Context

ADR 0065 cut both halves of the mechanics handbook from the canonical modules
and kept each claim's evidence-state word beside the rule, so the agent read
`[observed]`, `[inferred]`, `[contradictory]` or `[unresolved]` in its prompt.
The shipped prose followed the same habit: it narrated where ESPN's articles
disagree, what no source says, and what this project had seen, alongside the
rule itself.

None of that helps the agent act. A rule marked disputed, or set beside a second
reading, leaves the agent to settle what the handbook could not, on every turn
it meets it, and the narration costs tokens in the core that every prompt
carries.

## Decision

**The build removes each claim marker whole, its evidence state included.** The
canonical modules keep their markers and claim tables as the maintainer's
record, and nothing about how a claim is tracked changes.

**Shipped prose states the rule as ESPN would publish it.** This holds for the
handbook and for everything else the agent reads: its operating contract, its
skills, and its tool descriptions. It does not say how
a rule was established, where ESPN's sources disagree, or what they leave out.
Where the platform's behaviour is not known, the module either leaves it out or
states the rule that is safe under every reading, such as reading a value from
the league or acting on the earliest of several deadlines. The disagreement
stays in the evidence section and `evidence/contradictions.md`.

## Consequences

- An unsettled claim reaches the agent as a plain instruction, so choosing that
  instruction is the author's job when the claim is written or revised.
- A later observation that settles a claim changes its marker and, where the
  safe rule was stricter than the real one, the sentence.
