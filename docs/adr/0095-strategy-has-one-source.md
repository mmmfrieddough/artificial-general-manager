# ADR 0095: The strategy the agent reads is the only source of it

**Status:** Accepted; amends ADR 0068 and ADR 0073
**Date:** October 14, 2026

## Context

The common strategy existed twice. `knowledge/strategy.md` is what the plugin
puts in every prompt, written to the agent. `docs/strategy-spec.md` held the
same rules again in an authoring voice, with `STR-` identifiers, a map from
each section to the artifact meant to carry it, a provenance table, and a claim
that it controlled any implementation that disagreed with it. ADR 0068 added
the strategy contract check to keep the two in step, and the identifiers
survived ADR 0073 only because that check reads them.

ADR 0073 left the specification out of its scope, and its status line kept
saying frozen. An agent in #442 then read that exclusion as covering only the
identifiers and marked it living, to restore edits a review had withdrawn. No
one decided it. Both states cost something. Living, every strategy change is
written twice, as #492 was. Frozen, the routing table sends agents to a
document that still claims authority while it drifts, which is the failure ADR
0073 ended for the other specifications.

## Decision

**`knowledge/strategy.md` is the source of the common strategy.** A strategy
change edits that file and nothing else.

**The strategy specification is archived in place.** Its procedures for the
workflows no skill carries yet, such as waiver review, bidding, trades, and the
weekly plan, are design intent a skill author may start from. Wherever
`knowledge/strategy.md` or a shipped skill covers the same ground, those win.
It is not maintained, and its identifiers stay in it as history.

**The strategy contract check is removed.** It guarded against a rule dropped
from the rendering while the specification still read as though it were in
force. With one copy there is nothing for a rule to go missing from: dropping
one is the change itself, and it shows in the pull request that makes it.

## Consequences

- The unbuilt procedures get no upkeep until a skill is written from them, and
  will have drifted from the shipped strategy by then.
- ADR 0068's delivery decision stands: the whole common strategy is still in
  every prompt. Only its second copy and the check over it are gone.
