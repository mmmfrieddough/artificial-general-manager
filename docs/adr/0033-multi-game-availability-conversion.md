# ADR 0033: Convert ESPN multi-game projections to expected points with a published flat availability factor

**Status:** Accepted; capability gated on `OQ-ESPN-03`; factor source and values
amended by ADR 0035; the surface converted amended by ADR 0099; in season replaced by ADR 0153, whose
chance for each week varies by status and games missed
**Date:** August 1, 2026
**Amends:** ADR 0011

## Context

ESPN's own current projection guide states its methodology verbatim:

> "These are 17-game projections, which is why fringe players have little to no
> projection. Injuries will surely have an impact, so if you're comparing these
> to player props, be sure to factor in that risk. As a baseline, consider
> removing ~2 games worth of stats for QBs, WRs and TE, and ~3 games for RBs."
>
> — Mike Clay's 2026 NFL Projection Guide, ESPN, updated July 31, 2026

Two consequences follow. ESPN's multi-game projection carries **no injury
discount whatsoever**: a player who reliably misses half a season is projected
as though he appears in all seventeen games. And ESPN itself publishes the
correction it expects consumers to apply.

This was not anticipated. WF-06 and `STR-WF-TRADE` previously hedged the
multi-game surface on *availability* — use it "only if ESPN exposes a usable
league-applied value" — with no awareness that an available value could still be
unusable because of its methodology.

ADR 0011 makes ESPN's projection the sole numerical player forecast and
prohibits adjusting it. Read naively, that would require consuming a number
whose own publisher documents it as incomplete.

## Decision

ESPN publishes statistic **X** = *points conditional on appearing in 17 games*.
Multi-game decisions require statistic **Y** = *expected points*. These are
different quantities, not competing estimates of one quantity. Converting X to Y
using the publisher's own documented factor is a unit conversion, not a
disagreement with the publisher, and is therefore outside ADR 0011's
prohibition — which bars adjustment from "matchup, weather, usage, efficiency,
news, betting, rankings, trends, prior projection error, or other football
context." A flat positional availability factor is none of those and carries no
football context about any individual player.

### Permitted conversion

Per-game availability is `p = 1 − c/17`, where `c` is the source-published
games-missed baseline for the position — currently 2 for QB, WR, and TE, and 3
for RB. ADR 0035 replaced these values with measured ones and added a QB tier;
use its table, not this one. Applied to a rest-of-season value:

```text
expected_ros = ros_raw × p
```

The remaining-game count cancels, because the factor is a per-game rate and the
horizon is already carried by the rest-of-season figure. No calendar arithmetic
is required when a true rest-of-season value is available.

Games a player has already missed must not be treated as reducing the remaining
factor. Per-game injury hazard is approximately memoryless; a player who has
missed two games is not thereby safer. The factor applies uniformly across the
remaining horizon.

### Boundary conditions, all required

1. The factor is **published by the source**, quoted verbatim, dated, and
   carries an evidence state. A factor the project derives itself is not
   permitted. **Replaced by ADR 0035**, which permits a derived factor when it
   is measurement over public historical fact. Conditions 2–4 stand.
2. The factor is **flat within a position**. It may never vary by player, age,
   workload, injury history, archetype, or any other individual attribute.
3. It applies **only to the multi-game surface**. A weekly pregame projection is
   already a single-game estimate and is never converted.
4. Both the **raw ESPN value and the converted value are shown**, with the
   factor named. The raw value remains the authoritative source fact.

The conversion is deterministic code in `fantasy-engine` under `FR-REASON-005`.
The model does not perform this arithmetic and cannot vary the factor.

### Rejected: player-specific injury modeling

Varying the discount by player is prohibited, reaffirming
`docs/context-plan.md` §5.4.

Published work finds injury history carries some signal, and prior-season
injuries combined with age and body metrics do outperform nothing. Two findings
defeat the application here. **Exposure is the dominant confound**: players are
predicted to miss more games precisely when they are expected to play more, so a
naive proneness discount would systematically penalize the high-volume players
who are most valuable — worse than applying no adjustment at all. And every
working implementation located is a **paid commercial product**, which
`NFR-COST-003` excludes; no injury-history source is available to build one
from.

### Rejected: static-projection proxies

A full-season projection that does not update in-season must not be used as a
rest-of-season proxy, and rest-of-season must not be derived by subtracting
actuals from a static season total. A player injured in week 2 would show a
large fictitious remaining value. This holds regardless of unit conversion.

## Gating

The capability depends on ESPN exposing a rest-of-season value that updates
in-season. Whether it does, whether a true rest-of-season surface exists at all,
and whether the in-app weekly number shares the published guide's pipeline are
all open under `OQ-ESPN-03`. If the multi-game surface proves static, this ADR's
reasoning stands but the capability is not released and multi-game decisions
rest on current-week effects and complete-roster structure under `STR-EDGE-04`.

The factor is a dated external claim that can change without notice. RM-02
reverifies projection methodology each season.

## Consequences

- Multi-game comparison between a durable and a fragile player remains
  unadjusted for that difference. This is a known, accepted limitation, not an
  oversight, and the agent must not close the gap with judgment.
- Cross-positional multi-game comparison improves, since RB and QB carry
  different published factors.
- ADR 0011's bright line survives with one narrow, auditable exception whose
  legitimacy rests on the factor being published rather than derived.
- The mechanics handbook gains the verbatim methodology statement as a dated,
  evidence-linked claim.
- Trade evaluation gains a defensible multi-game input, or a documented reason
  it has none.

## Alternatives rejected

- Consuming the 17-game value unconverted, which knowingly overvalues every
  player and overvalues running backs most.
- Declining the multi-game surface entirely, which was the prior position; it
  discards a usable input over a correction the source itself supplies.
- Deriving project-specific positional factors from observed data, which is the
  competing-forecast activity ADR 0011 exists to prevent. **Reversed by ADR
  0035**: counting games played is arithmetic over recorded fact rather than a
  forecast, and no usable published figure exists.
- Player-specific injury risk ratings, fragility scores, or games-missed models.
- Treating already-missed games as reducing remaining risk.
