# ADR 0108: Reordering waiver claims the owner already approved needs no further approval

**Status:** Superseded by ADR 0128
**Date:** October 17, 2026
**Amends:** [ADR 0101](0101-owner-granted-approvals.md)

## Context

ADR 0101 commits the stance every installation starts from: the product writes
without asking only what it carries itself, the draft board, the withdrawal of an
approved trade offer at the point named when it was approved, and the disclosed
deadline default. Anything further is granted by the owner, per installation.

Between the plan and the run, projections update and contention changes, so a
later check often finds a better order for the same claims. The order decides which
approved claims can succeed, but every claim in it was approved, and a new order
adds or drops no one the owner did not approve. Asking again for each reorder
adds a message overnight and nothing else.

## Decision

**Reordering pending waiver claims the owner already approved is a write the
product makes without asking**, said once when it is made. A claim naming a
different player, a fallback included, is a new claim and needs the owner's
approval, given in conversation or recorded as an approval for later.

## Consequences

- The operating contract names this write beside the draft board, and the
  product specification lists it with the writes the product carries.
- An owner who wants the agent to swap fallbacks too grants that per
  installation, as ADR 0101 provides.
