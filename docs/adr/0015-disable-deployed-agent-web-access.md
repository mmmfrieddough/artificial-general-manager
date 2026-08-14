# ADR 0015: Disable generic web access for the deployed fantasy agent

**Status:** Accepted
**Date:** July 26, 2026
**Amended:** August 1, 2026 — removed the sanitized capability-gap backlog
clause. The decision itself is unchanged; the removed clause named a mechanism
that had no permitted destination. See the retired `FR-MECH-011`.

## Context

The deployed fantasy agent needs authoritative league state, curated
mechanics and strategy, and later explicitly selected football-status
sources. Generic web search would introduce uncontrolled provenance,
prompt-injection exposure, variable availability, privacy concerns, and
unclear authority. It would also let runtime search silently compete with
reviewed repository knowledge.

Human-directed repository maintenance sessions have a different trust and
review model and still need web research.

## Decision

Disable generic web-search and browser capabilities for the deployed fantasy
agent. Do not expose them as ordinary workflow tools.

External operational data enters only through explicitly designed, bounded
project integrations with source, authority, freshness, privacy, and failure
contracts. Stable knowledge enters through reviewed repository-controlled
references. Unknown information remains unknown rather than triggering
unbounded browsing. When missing information could materially change a
recommendation, the agent identifies the gap, explains its effect, and asks
the owner or gives a qualified answer. That conversation is the whole record;
the deployed agent writes no gap artifact anywhere.

Human-directed maintainer sessions may use the web to research repository
updates. Their results become operational authority only after review and a
version-controlled change.

Re-enabling generic deployed-agent web access requires a new ADR addressing
the concrete use case, source authority, prompt injection, tool scope,
privacy, observability, and why bounded integration or curated maintenance is
insufficient.

## Consequences

- Runtime provenance and authority remain bounded.
- The agent cannot answer every exceptional current-information question
  without a dedicated integration or later repository update.
- Observed gaps, rather than anticipated completeness, determine whether a
  bounded source deserves implementation.
- Research and operations have an explicit trust boundary.
- OpenClaw tool filtering and deployment tests must prove the capability is
  absent from the model-visible catalog, not merely denied at invocation.

## Alternatives rejected

- Unrestricted browser or web-search tools.
- Web search used only when the agent feels uncertain.
- Keeping search available only for an owner phrase or prompt instruction.
- Live search results overriding the mechanics handbook or strategy.
- Relying only on prompt instructions while leaving generic web tools exposed.
