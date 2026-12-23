# ADR 0035: Derive the availability factor by measurement over public game logs

**Status:** Accepted; capability gating unchanged (`OQ-ESPN-03`); limited to the preseason conversion by ADR 0154
**Date:** August 2, 2026
**Amends:** ADR 0033 — replaces boundary condition 1 and the factor values
**Evidence:** `tools/nfl-availability/` (reproducible), `docs/research/espn-draft-api.md` §8.1

## Context

ADR 0033 converts ESPN's 17-game projection to expected points with a flat
positional games-missed factor, and requires that the factor be **published by
the source**. Boundary condition 1 states it plainly:

> The factor is published by the source, quoted verbatim, dated, and carries an
> evidence state. **A factor the project derives itself is not permitted.**

That rule was written to protect ADR 0011's bright line: the project must not
construct a competing player forecast. Deferring to the publisher looked like
the conservative choice.

Two things undermine it.

**ESPN's figure is not a measurement.** The quoted text — "*As a baseline,
consider removing ~2 games worth of stats for QBs, WRs and TE, and ~3 games for
RBs*" — is advice to readers, with a tilde and the word "baseline". ESPN did not
publish an injury rate; it published a rule of thumb. Deferring to it is not
deferring to the publisher's measurement, because there isn't one. Treating it
as authoritative gave a round number more standing than it has earned.

**The quantity is a historical fact, not a forecast.** How many games players at
a position actually played is recorded in public game logs. Counting them is
arithmetic over facts. It produces no opinion about any individual player, which
is the test ADR 0033 itself articulates when it permits the conversion at all:
the factor "carries no football context about any individual player."

A search for a better published figure found none. The available sources are
single-season analyses, team-level Adjusted Games Lost, or academic work that
has moved toward weighting methodology rather than descriptive positional rates.
The number we want is not published in usable form, so the choice is between
measuring it and inheriting a rule of thumb.

## Decision

**Derive the factor by measuring games played, and treat the derivation itself
as an auditable artifact.**

`p = 1 − c/17`, with `c` from eleven `Y-1 → Y` season pairs (2014–2025,
pre-2021 rescaled to a 17-game basis):

| position | `c` | `p` | ESPN published |
|---|---|---|---|
| QB, projection rank 1–16 | 2.51 | 0.8524 | 2 |
| QB, projection rank 17+ | 4.44 | 0.7388 | — |
| RB | 3.38 | 0.8012 | 3 |
| WR | 2.56 | 0.8494 | 2 |
| TE | 3.10 | 0.8176 | 2 |
| K | 3.15 | 0.8147 | — |
| D/ST | 0 | 1.0 | — |

**Games played, not injury.** A quarterback benched for performance produces
nothing, exactly as an injured one does, so the fantasy-relevant quantity is
availability broadly: injury, benching, holdout, suspension, job loss. This is
why these figures run above injury-only sources, and conflating the two produces
exactly the wrong conclusion — an injury-only reading makes ESPN's QB figure
look too high when the correct comparison makes it slightly low.

**One tier rule, for quarterbacks only.** Quarterbacks ranked 17th or worse by
projection miss 2.17 more games than the top eight, 95% interval `[0.80, 3.52]`.
This is the only tier effect that survives, and it was specified in advance
rather than found by scanning, so it owes no multiple-comparison correction. It
is keyed to **projection rank**, which is a statement about expected role, and
it does not violate the per-player prohibition below: every quarterback at a
given rank receives the same factor.

**D/ST is structurally zero.** A team defence does not miss games.

### Boundary conditions

Condition 1 of ADR 0033 is replaced. Conditions 2, 3 and 4 stand unchanged.

1. **A derived factor is permitted only as measurement over public historical
   fact.** It must be reproducible from a committed script against a public
   source, report confidence intervals, and state what it measures. A factor
   that models, predicts, or extrapolates is not measurement and remains
   prohibited.
2. The factor is **flat within a position and tier**. It may never vary by
   player, age, workload, injury history, archetype, or any other individual
   attribute. *(unchanged)*
3. It applies **only to the multi-game surface**. *(unchanged)*
4. Both the **raw ESPN value and the converted value are shown**, with the
   factor named. *(unchanged)*

### What this does not change

Player-specific injury modelling stays prohibited, and ADR 0033's reasons stand:
exposure is the dominant confound, and every working implementation located is a
paid product excluded by `NFR-COST-003`. Measuring a positional base rate is a
different act from predicting an individual.

## Consequences

- The factor is now **reproducible rather than inherited**. `tools/nfl-availability/`
  re-runs in about a minute against nflverse, so RM-02's seasonal reverification
  becomes a script rather than a re-reading of ESPN's guide.
- **Confidence intervals are available**, and they are wide. Only the QB tier
  effect is statistically established; every pairwise *positional* difference
  spans zero under a cluster bootstrap. Point estimates remain the best available
  estimates, but the ADR does not claim the positional ordering is demonstrated.
- **Tight end changes most.** ESPN groups TE with QB and WR at 2 games; measured,
  tight ends are closer to running backs at 3.10.
- **The QB tier rule is inert in shallow leagues** — a 8–10 team league drafts
  about ten quarterbacks, so rank 17+ never enters the pool. It becomes material
  in 12–14 team leagues and substantially so in superflex, and it applies
  in-season to streaming and waiver decisions where that population is exactly
  who is being evaluated.
- **The effect on a draft board is small**: against ESPN's figures, 52 of 128
  draftable picks change rank, mean move 0.55 places, maximum 4.
- ADR 0011's bright line survives. The exception widens from "published" to
  "published or measured", and measurement is the more auditable of the two.

## Open

**In-season application of the QB tier rule needs a check first.** The rule rests
on ESPN projecting every plausible starter at full time — verified preseason,
where QB20 projects at 70% of QB1 and the cliff only arrives at QB32. In-season
rest-of-season projections may already discount expected role, in which case
applying the tier factor would double-count it. Until that is checked, the tier
rule is preseason-only.

## Alternatives rejected

- **Keeping ESPN's published figures.** Defensible for RB and WR, wrong for TE,
  and it forgoes intervals entirely. Its only real advantage was the appearance
  of deference to a source that had not in fact measured anything.
- **Pooling to a single uniform factor.** A uniform factor is a mathematical
  no-op for ranking — every value and every baseline scales identically — so it
  would silently disable the conversion for board-building while appearing to
  apply it. It also imposes an equality the data does not assert.
- **Adopting a third party's injury curve** (BEER's tier-varying games figures,
  or a single-season blog analysis). Importing an outside forecast is what
  ADR 0011 prohibits, and these are estimates rather than counts.
