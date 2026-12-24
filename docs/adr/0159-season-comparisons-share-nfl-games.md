# ADR 0159: Season comparisons share NFL games

**Status:** Accepted; amended by ADR 0164 and ADR 0167
**Date:** December 22, 2026

## Context

When an NFL quarterback and his receiver start for different fantasy managers, both managers have to get the same completion. Changing a lineup should also leave that completion where it was. Drawing a total per fantasy team loses both properties.

## Decision

Run the joint model as an optional season experiment. Draw each relevant NFL game once per run and score the resulting player stats under each alternative's rules. An absence both redistributes NFL opportunities and decides whether a fantasy bench player fills the seat. Alternatives that change availability or the NFL forecasts need separate draws on the same run numbers.

Use array operations for the parts common across runs, including scoring and the regular season table. Keep the existing seating, seeding, and playoff rules where decisions branch. The array dependency is optional because the installed model does not use it. Keep the historical training files and forecast preparation outside the engine so a season run needs only the prepared inputs.

## Consequences

The installed odds still use the existing team distributions. Adopting the joint model there needs a separate decision on projection policy, complete scoring coverage, and a practical running time. A set fantasy win probability or point total does not determine NFL stats, so this experiment cannot use those overrides.
