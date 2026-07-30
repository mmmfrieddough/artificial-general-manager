# ADR 0025: Use ESPN Fantasy, NFL.com weekly injury reports, and optional ESPN NFL enrichment

**Status:** Accepted

**Date:** July 29, 2026

**Related:** [ADR 0011](0011-espn-projection-authority.md),
[ADR 0023](0023-conservative-browser-compatible-espn-client.md), and
[ADR 0024](0024-three-mcp-shared-source-state.md)

**Amended by:** [ADR 0026](0026-official-game-day-inactives.md), which adds
current game-scoped NFL.com inactive retrieval without claiming historical
inactive coverage and defers social reporting feeds.

## Context

The current fantasy reference, Fantasy Events, and agent workflows need
availability facts beyond numerical projections. The design previously promised
official injury and practice information, roster/depth state, transactions,
return timelines, and game-status changes without selecting providers or
proving that free sources supplied each field.

The project is personal and must not require a paid data subscription. It should
also minimize upstreams, polling, adapter maintenance, identity joins, and
conflicting authorities. The deployed agent has no generic browser or web-search
capability, so any runtime source must have a bounded integration behind
`fantasy-data`.

A July 2026 source experiment found:

- ESPN Fantasy already supplies the operational league view, ESPN player IDs,
  current NFL team and eligibility, injury designation, league-applied
  projection, actuals, opponent, kickoff, game progress, and lock state.
- NFL.com's server-rendered weekly injury-report pages supply the latest
  published official practice participation, injury reason, and game
  designation without authentication or JavaScript.
- ESPN's general NFL JSON surfaces can optionally add ESPN-ID-compatible depth
  order, roster/status, transaction descriptions, and attributed injury notes.
- Sleeper's full NFL player dataset is large, constrained to one retrieval per
  day, sparse for current practice data outside the season, and incomplete for
  ESPN/GSIS identity.
- nflverse is useful for historical research, but its injury source stopped
  after 2024 and its current depth data is a delayed normalized copy of ESPN.

No evaluated free source proved complete structured daily practice history,
exact reserve-list return eligibility, a complete typed NFL transaction ledger,
stable historical game-day inactive retrieval, or guaranteed return timetables.

## Decision

Use the smallest initial runtime source set:

1. **ESPN Fantasy** is authoritative for fantasy league state and actions and is
   the operational source for ESPN eligibility, current team, projection,
   schedule/game/lock state, and urgent availability designation.
2. **NFL.com weekly injury reports** are the narrow official source for the
   latest published weekly practice participation, injury reason, and game
   designation. The system does not claim a Wednesday-to-Friday history,
   publication timestamp, or official inactive status from these pages.
3. **ESPN general NFL sources** may be released behind `fantasy-data` only for a
   defined consumer. Initial candidates are descriptive depth order, available
   roster/list status, material real-NFL transaction descriptions, and concise
   attributed availability notes. They are enrichment, not a competing
   projection source or independent depth authority.

All retained facts carry provider, observed time, applicable effective/game
scope when available, freshness/cache health, and missing/degraded semantics.
Source-specific absence remains unknown; it is not converted into a negative
fact. ESPN-ID joins are preferred. NFL.com rows use normalized
team/name/position matching with an explicit ambiguous/unmatched path; player
slugs are not canonical identity.

The runtime does not initially use Sleeper or nflverse. Either may remain a
maintainer-side research or fixture aid, but adding one as a live source
requires a new retained use, source contract, and decision.

Polling remains consumer-driven and conservative:

- ESPN Fantasy uses the shared cache, exact-request conditional
  revalidation/ETag behavior, and refresh coordination from ADRs 0023–0024.
- NFL.com injury pages are fetched on demand or in expected report windows;
  normalized table content is hashed because validators and row timestamps are
  not available.
- ESPN Core API responses honor the observed 15-minute cache horizon.
- ESPN Site API reads are team/player scoped and locally cached; the large
  league-wide injury payload is not polled.

Do not build a shadow-mode comparison subsystem before the season. The owner
may manually spot-check source coverage and adjust parsers, precedence, or
cadence during the season. Seasonal latency and rare-status calibration are
operational tuning, not reasons to add another live source now.

## Consequences

- The project has only two upstream organizations—ESPN and NFL—and no new paid
  credential or deployment secret.
- Fantasy Data MCP can be enabled with the first NFL.com weekly-injury
  capability; ESPN general NFL enrichments can land independently afterward.
- Product language must distinguish ESPN operational status, NFL.com official
  weekly report facts, advisory ESPN depth order, and optional attributed
  narrative.
- Daily practice progression, complete roster-list semantics, complete
  transactions, exact return eligibility, historical official inactive lists,
  and guaranteed return windows are not promised.
- Player identity matching and HTML parser drift become explicit test and
  operational risks.
- A lightweight, dated terms/robots/attribution and fixture-retention review is
  still required before release; public technical access is not itself a
  license.
- Runtime load is bounded by relevant teams/players, source cache behavior, and
  consumer need instead of comprehensive league-wide polling.

## Alternatives rejected

- Pay for a consolidated commercial football-data API.
- Use Sleeper as a daily live metadata mirror merely because its endpoint is
  convenient.
- Use nflverse as a live injury authority despite the post-2024 coverage gap.
- Scrape several news, beat-reporter, roster, and transaction sites to recreate
  missing completeness.
- Treat ESPN general NFL depth order or attributed notes as an independent
  projection or workload model.
- Promise fields that were not demonstrated by the selected sources.
- Build automated shadow-mode comparisons before an actual seasonal discrepancy
  shows the need.

## Later amendment

ADR 0026 adds NFL.com's current game-day inactive publication as an approved
source. The source experiment's inability to prove stable historical inactive
retrieval remains true; the runtime needs only current, game-scoped facts. ADR
0026 also replaces vague report-window behavior with bounded publication-window
checks, defines game-scoped inactive snapshot/event handling and authority, and
records the decision not to add paid X or scraped social feeds initially.
