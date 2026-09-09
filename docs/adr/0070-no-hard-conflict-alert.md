# ADR 0070: The hard-conflict alert is not built, because ESPN suppresses almost every conflict itself

**Status:** Accepted; drops `FR-CONTEXT-012` and `FR-CONTEXT-013`  
**Date:** September 8, 2026  
**Relates to:** ADR 0011 (ESPN projection authority), ADR 0012 (replaceable
current fantasy reference)

## Context

`FR-CONTEXT-012` requires the reference renderer to emit a compact alert for
three deterministic incompatibilities: a sourced exclusion beside a positive
projection, a bye or absent game beside a positive projection, and an identity
or club mismatch between the roster record and the projection record.
`FR-CONTEXT-013` fixes what such an alert may say and forbids it inferring why
ESPN differs or building a replacement forecast.

Both were written before anything had been observed about whether the three
cases occur. Measurement against the bound league says they barely do, and
`docs/research/espn-read-capability-matrix.md` §4.4 carries the numbers.

**The exclusion case is ESPN's own job and ESPN does it.** Of 1,036 pool
players, 64 carried an excluding designation and 62 of those carried no
projection value at all. The two exceptions were `0.43` and `0.01`, which no
lineup decision turns on. The reference reads figures only for the owner's
roster and pending transactions, so the rate that reaches a rendered document
is lower again: on the roster this was measured against, the rule fires never.

**The bye case is real and confined to team defences.** A club's bye suppresses
the weekly projection for every position except D/ST, where the row keeps a
populated component map and a positive total. That is a genuine contradiction
and it recurs for every defence held through a bye.

**The mismatch case has no observed instance** and cannot be provoked on demand.

Against that, the contradiction the surviving case would announce is already
stated three times beside the number. The rendered roster line carries the bye
next to the projection, and the two player-shaped tool results carry a bye week
and a game marked as a bye alongside the projected points. An alert would be a
fourth statement of a fact nothing is hiding.

The alert also reaches the wrong surface. It renders into ambient prose, while
the lineup tools that turn a projection into a recommendation read no
availability at all and would keep their own answer unchanged.

## Decision

**The hard-conflict alert is not built, and `FR-CONTEXT-012` and
`FR-CONTEXT-013` are dropped rather than implemented.** No block is added to
the reference, and no rule set exists to extend later.

**No projection is suppressed upstream to compensate.** A figure ESPN publishes
for a player who cannot play is mis-scoped rather than wrong, and it stays
readable exactly as ESPN sent it. Deleting it would destroy the evidence that
the conflict exists at all, and it would break the only signal available for
whether ESPN has incorporated an availability event, which `FR-CONTEXT-014`
depends on.

**Where a bad projection has to be stopped, it is stopped where the decision is
made.** A tool that recommends a lineup owes the owner an answer that does not
seat a player who cannot play, and that obligation sits with the tool rather
than with a sentence in ambient context.

## Consequences

- The reference renders a bye and a projection side by side, unannotated, for a
  team defence in its bye week. The bye is stated on the same line.
- Nothing is added that would have to be maintained through the season for a
  case measured at two occurrences in a thousand rows.
- If a club's game-day inactive list turns out to sit beside a full projection
  while ESPN still publishes an ordinary designation, that is a materially
  different case from the ones measured here: it is decision-sized, it lands
  inside the window a lineup can still be changed, and this record does not
  decide it. Establishing whether it happens is a research question, and a
  capability built on the answer would be a new decision.

## Alternatives rejected

- **Build the three rules as written.** Two of them have no observed instance
  and the third restates a fact already on the line. The cost is a permanent
  block, its rules, and its tests, against a failure nobody has seen.
- **Build only the bye rule.** Cheaper, and it still adds a fourth statement of
  something said three times already, on the surface furthest from the decision.
- **Suppress the projection in the parser.** The bye lives in the season
  schedule and the projection in the player document, so the parser would need
  a second read to do it, and would stop being a faithful record of what ESPN
  answered. It also hides the very thing an alert exists to reveal.
- **Add a materiality floor so only decision-sized conflicts alert.** It invents
  a threshold no requirement states, and the number it would have to be tuned
  against is the one this record shows almost never appears.
