# ADR 0011: Treat ESPN's league-applied pregame projection as authoritative

**Status:** Superseded by ADR 0192; multi-game conversion carved out by ADR 0033, whose factor
source was then widened by ADR 0035; an estimate of ESPN's own pending update
carved out by ADR 0097, and extended by ADR 0106 to a change of role and a
branch ESPN has not priced; its rule that a missing projection is unknown
replaced by ADR 0113, under which a projection ESPN does not publish is zero;
its rule keeping historical projections out of agent context amended by
ADR 0114, under which the agent may read the installation's recorded history
when it asks for it; weather made a recorded input by ADR 0125; the season
model scoring ESPN's projected stat lines itself by ADR 0135, and the
reference scoring them so by ADR 0151; each week counted for this
system's chance the player plays it by ADR 0154; and the matchup page's odds
drawn from the season model's own simulated stat lines by ADR 0169  
**Date:** July 25, 2026  
**Amended:** August 1, 2026 — recorded the counter-evidence on ensembling, the
affirmative rationale for adherence, and the market boundary that separates a
claim about a player from a claim about a manager. The decision is unchanged.

## Context

ESPN publishes a current weekly player projection already adjusted to the
league's scoring rules. Public and empirical research shows that ESPN's process
incorporates many of the same matchup, weather, injury, role, opportunity, and
trend inputs the agent might otherwise inspect.

Giving those inputs to the model for point adjustment would consume attention,
invite unsupported claims that the agent can outperform a dedicated projection
process, and frequently double-count information. No investigated alternative
met the project's requirements for free ongoing automated use, exact scoring
compatibility, dependable coverage, freshness, licensing clarity, and
demonstrated incremental value.

### Counter-evidence, recorded deliberately

Published accuracy work does not support single-source superiority. Aggregation
consistently outperforms individual projection sources, while any single source
swings unpredictably between seasons. Read narrowly, that is evidence an
ensemble would beat ESPN alone, and this ADR should not read as though the
choice were made without knowing it.

Three constraints outweigh it here. ESPN's projection is already applied to the
league's exact scoring rules, while third-party projections are raw-stat
forecasts requiring a conversion step that introduces its own error. A
qualifying free source with dependable coverage and licensing clarity has not
been found, and `NFR-COST-003` excludes paid data. And an ensemble the agent
assembles at reasoning time is indistinguishable in practice from the narrative
adjustment this ADR exists to prevent.

The decision therefore stands, but on a cost and containment argument rather
than on a claim that ESPN alone is the most accurate obtainable forecast.

### Why adherence is an advantage, not only a restriction

The same accuracy research finds model projections outperform expert and crowd
rankings by a wide margin, and that a consensus beats most of the individual
experts composing it. Typical human adjustment subtracts accuracy. Against a
field that sets lineups and values trades by feel, faithfully using a good
projection is itself a source of edge, which is a stronger reason to hold the
line than the absence of evidence for adjusting. That advantage narrows as
opponents become more disciplined; the policy does not change with field
strength, but claims about its magnitude should.

### The market boundary

The market in a fantasy league is the other managers' subjective valuations,
not ESPN's projection. This ADR constrains what the agent may believe about a
*player*. It does not require assuming other managers value players as ESPN
does, and it does not prohibit acting on an observed divergence between a
counterparty's apparent valuation and ESPN's, since such a trade is scored
entirely in ESPN's numbers and needs no independent forecast. `STR-EDGE-04`
and `STR-WF-TRADE` carry the operative rules.

## Decision

Use ESPN's current pregame, league-applied player projection as the sole
numerical player-performance forecast.

The agent must not add to, subtract from, ensemble, recalibrate, or replace that
value using matchup, weather, usage, efficiency, news, betting, rankings,
trends, prior projection error, or other football context.

Hard eligibility, availability, roster membership, schedule, lock, and
source-health facts may make a projection unusable. Missing is unknown, not
zero, and does not authorize a homemade forecast.

Identify the projection surface, horizon, scoring context, and game state.
Pregame, live, season, and rest-of-season values are distinct. Present the
weekly number as ESPN's central estimate rather than asserting it is a mean,
median, floor, or ceiling.

Retain only the current value, recent actual league-scored results, and a
nullable time when the system first observed the numerical value change. Do
not retain historical projection or projection-error histories in agent
context.

### Multi-game surfaces carry a known bias

ESPN's multi-game projection is a 17-game figure containing no injury discount,
and ESPN publishes the flat positional correction it expects consumers to apply.
The multi-game surface is therefore not merely of uncertain availability — it is
known-biased upward, and unevenly across positions. ADR 0033 governs the narrow
published-factor conversion that makes it usable, the prohibition on
player-specific injury modeling, and the prohibition on static-projection
proxies. This ADR's rule remains unchanged for the weekly pregame surface, which
is never converted.

## Consequences

- Lineup optimization uses ESPN values without narrative point adjustments.
- Player usage, efficiency, matchup, weather, betting, public-market, kicker,
  and D/ST analysis feeds are not planned product integrations.
- The agent still needs current identity, legality, availability, league,
  transaction, roster-construction, and projection-lag facts.
- A cached ESPN value remains usable and marked when refresh fails.
- An absent projection produces degraded uncertainty, not zero points or a
  fallback model.
- The policy can be reopened only through a new decision supported by a
  qualifying source and evidence of incremental value.

## Alternatives rejected

- Agent-created projections from football facts.
- Narrative adjustments to ESPN points.
- Projection ensembles without a qualifying free exact-scoring source.
- Converting rankings or sportsbook information into projected fantasy points.
- Using historical projection over/underperformance as a current-player bias
  signal.
- Momentum, mean-reversion, or trend reasoning over player output, and any
  running player-value index. These are competing forecasts wearing market
  vocabulary. Counterparty valuation divergence is the permitted form and is
  distinct: it makes a claim about a manager, not about a player.
