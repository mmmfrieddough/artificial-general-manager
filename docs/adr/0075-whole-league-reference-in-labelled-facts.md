# ADR 0075: The current fantasy reference covers the whole league, written as labelled facts

**Status:** Accepted; amends ADR 0012; amended by ADR 0110, which corrects what its placement costs
**Date:** September 26, 2026

## Context

ADR 0012 put a current fantasy reference in front of every outer turn and
called for "compact English hard facts". The build narrowed it to the owner's
team: one roster, one matchup, the owner's remaining opponents. A mock of every
planned block, built from the live test league and reviewed by the owner, showed
two problems. It lacked what a manager reads from the site's league pages, and
its sentences ("ESPN projects a 2nd place finish") cost tokens without carrying
anything a label does not.

## Decision

The reference covers the whole league: every matchup of the current period,
every rostered player exactly once under his team, the relevant available
players, the week's NFL games, and the full league schedule. `docs/product-spec.md`
§5.4.1 lists the contents.

It is written as labelled facts rather than sentences: a list of like things is
one header line and one line per item, a single fact is `Label: value`, and
meaning a label does not carry is stated once per block.

Player notes, their analysis, ESPN's outlooks and depth charts stay on demand.
A week of notes on the test league's rostered players was almost entirely
injury updates and game recaps the player rows already carry. The agent's own
weekly plan is not carried.

## Consequences

- The mock came to about 6,400 tokens for a 4-team league, and an estimated
  9,500 for 10 teams, mostly roster rows, inside the context plan's placeholder
  budget.
- Every field added to the reference has to reach a tool as well, and
  `just parity` sees new reads but not new fields.
- ADR 0012's cache boundary does not exist in the slot the reference occupies.
  It is sent uncached on the first model call of every turn and cached for the
  rest of that turn. Placing it earlier, in the system prompt, would cost more,
  because each change would re-send the whole conversation history uncached.
