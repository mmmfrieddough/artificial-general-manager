# ADR 0084: Tests of code need no argument; checks over text do

**Status:** Accepted; amends ADR 0040, replacing its governing rule  
**Date:** October 3, 2026

## Context

ADR 0040 cut a verification plan that had grown into manual behavior catalogs,
contract and integration suites, and validators that checked prose against
prose. It did so with a rule broader than what it was cutting: a test earns its
place only when the failure it catches is silent and expensive. Under that rule
an ordinary unit test needs an argument, since a broken parser raises, and the
testing strategy carried one for its unit tests that rested on who reviews the
code. What had grown out of proportion was the catalogs and the checks over
text, not tests of code.

ADR 0040 also rested its scope on there being one installation with one user,
which ADR 0083 withdraws.

## Decision

**Tests of code need no argument for their place, and are neither required
beyond the behavior a change adds nor discouraged.**

**What is discouraged is checking text:** tests and standing checks whose
subject is documentation, prompts, skill or agent prose, exact wording, or
whether documents agree, and catalogs of manual behavior exercises. A new one
needs a failure that is both silent and expensive, the bar ADR 0040 set, now
aimed at the kind of check it was written against.

The checks over text already in place stay. Automated tests still do not
invoke an LLM, and secret scanning, `ruff`, and `mypy` still run on every
change.

## Consequences

- `docs/testing-strategy.md` §1 states this rule, and §2.1 loses the argument
  its unit tests carried.
- `AGENTS.md` stops telling agents not to add tests, and tells them not to
  test text.
- ADR 0040's removals stand; this changes the rule that would judge a new
  addition, not what was removed.
