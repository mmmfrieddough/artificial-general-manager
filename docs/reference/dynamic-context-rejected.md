# Rejected Dynamic-Context Candidates

**Status:** Decision rationale reference  
**Last updated:** August 1, 2026
**Authoritative retained set:** `docs/product-spec.md` §5.4.1  
**Detailed exploration:** `docs/design-context-candidates.md` and
`docs/design-expansion.md`

This file deliberately sits below the product and architecture contracts. It
preserves why discarded candidates are not planned so future discussion does
not restart from the original wishlist. It is not content for the agent's
runtime reference.

## 1. Projection-building football data

Rejected:

- team records, momentum, scoring/defensive efficiency, offensive identity,
  tendencies, pressure/coverage rates, fantasy points allowed, and power
  rankings;
- player snaps, routes, carries, targets, shares, air yards, red-zone work,
  alignment, rotations, game-script usage, and with/without splits;
- player box-score game logs beyond recent league-scored fantasy points,
  efficiency, expected touchdowns, regression measures, splits, and
  opponent-adjusted production;
- NFL past, remaining, playoff, and position-specific strength of schedule;
- routine weather, venue/roof/surface effects, travel, rest, betting lines,
  totals, movement, and referee tendencies; and
- kicker and D/ST construction inputs.

Reason: these fields primarily exist to construct or adjust a numerical player
forecast. ADR 0011 makes ESPN's current league-applied pregame projection the
sole forecast, so retaining them would consume attention and encourage
double-counting.

This does not reject fantasy-league strength of schedule, which is a
league-relative calculation based on opponents' actual fantasy-team scoring.

## 2. Competing forecasts and public market signals

Rejected:

- external projection ensembles under the currently investigated source set;
- weekly, rest-of-season, dynasty, or keeper rankings from outside sources;
- ownership/start percentages, public add/drop trends, ADP, trade-value charts,
  public waiver/FAAB recommendations, and market movement;
- sportsbook player props; and
- algebraic conversion of rankings or incomplete standard/PPR totals.

Reason: no source met the complete free, authorized, stable, timely,
exact-scoring, adequately covered, and demonstrably additive bar. Popularity
signals also introduce scoring mismatch and crowd bias without enabling a
league action that cannot be derived from actual availability and ESPN values.

ESPN's own usable league-applied rest-of-season projection remains conditional
planned workflow data; it is not an external competing source.

## 3. Historical projection analysis

Rejected:

- historical weekly player projections;
- historical projected fantasy-team totals;
- projection-versus-actual histories;
- overperformer and underperformer lists; and
- locally retained projection revision logs.

Reason: they invite the inference that past projection error should alter the
current ESPN forecast. The only local projection persistence is the latest
full-precision value and nullable time when a different value was first
observed.

Scope clarified August 1, 2026: this rejection is about adjusting the forecast.
It does not reach the counterparty-valuation use added in `STR-EDGE-04`, which
compares the current projection against the three or four recent actual results
already retained in the reference to locate where another manager's valuation
may have drifted. That use makes a claim about a manager rather than a player,
introduces no historical projection, and requires no new retention. Anything
needing a stored history of what ESPN projected in a past week remains
rejected.

## 4. Injury and availability overreach

Rejected:

- numerical injury probability from age, position, archetype, workload, or
  medical history;
- generalized recurrence labels and injury-risk scoring;
- post-return usage/performance models;
- usage with and without an absent teammate;
- detailed rehabilitation histories; and
- a dedicated lower-authority beat-reporter practice-observation feed.

Reason: ESPN operational status, the latest published official weekly practice
and game designation, current game-scoped official inactive rows when
available, optional source-reported roster/list state, and bounded attributed
availability events are sufficient for the retained behavior. Exact
reserve-return eligibility and guaranteed return timelines are not promised by
the selected sources. The rejected fields would require a medical-risk or
opportunity model the product has not approved.

Age, career year, and draft year may still appear only in an applicable
keeper/dynasty workflow as roster-horizon facts, not injury or weekly-point
inputs.

## 5. Unstructured prose and speculative knowledge

Rejected:

- LLM-generated ambient player/team summaries;
- player scouting narratives and open-ended agent hypotheses;
- full articles, long excerpts, long-form commentary, rumor aggregation, and
  trade rumors;
- revenge-game narratives, generic awards, and tiny-sample stories; and
- generalized “decisions and lessons learned” memory.

Reason: these add prompt-injection, provenance, licensing, contradiction,
expiry, hindsight, and self-reinforcement problems without an approved
consumer. The retained event tape contains only bounded attributed facts or
exact concise headlines with a current roster, availability, depth, or
game-status use.

## 6. Duplicate or obvious derived views

Rejected as separate fields or blocks:

- repeated ownership/starting status outside the canonical roster-slot record;
- repeated opponent, kickoff, bye, venue, or game state outside the canonical
  game record;
- separate team schedules and player schedule copies;
- separate transaction categories for trades/releases/signings;
- separate backup chains in injury, team, and roster sections;
- same-offense exposure and quarterback-receiver stacks; and
- repeated injury/bye alerts that are outputs of one exposure calculation.

Reason: raw facts appear once. A derived value is duplicated only when it is an
approved concrete calculation that is important and not reliably obvious to
the model, with its formula and sample size visible.

## 7. No miscellaneous on-demand bucket

Data is not retained as a planned integration merely because the agent could
conceivably investigate it. The deployed agent has no generic browsing
capability. A separate human-directed maintainer session may research whether
an exceptional need justifies a durable source and bounded integration, but
that possibility does not create a runtime schema, refresh process, test
obligation, or context field.

Reopening a rejected integration requires:

1. a concrete consuming behavior;
2. evidence the behavior adds value under ADR 0011;
3. a feasible, authorized, reliable source;
4. explicit authority, freshness, missing, cached, and conflict semantics;
5. bounded canonical schema and retention;
6. security and licensing review; and
7. product approval plus corresponding architecture and test changes.
