# ADR 0011: Treat ESPN's league-applied pregame projection as authoritative

**Status:** Accepted  
**Date:** July 25, 2026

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
