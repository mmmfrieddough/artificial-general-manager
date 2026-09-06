# ADR 0013: Use a curated mechanics handbook with full-first context inclusion

**Status:** Accepted; verification obligations narrowed by ADR 0040; the
deferred inclusion mode settled by ADR 0065
**Date:** July 26, 2026

## Context

The fantasy agent must understand basic fantasy football, ESPN-specific
mechanics, platform enforcement, configurable-setting semantics,
commissioner controls, conduct guidance, and edge cases. ESPN does not publish
one complete current rulebook; the effective behavior is distributed across
support articles, guides, active settings, and empirically observed platform
behavior.

A copied page corpus would not resolve contradictions or distinguish generic
semantics from one league's selected values. Independently maintained full and
summary documents would drift. The handbook must also coexist with policy,
strategy, memory, conversation history, and the replaceable current fantasy
reference.

## Decision

Maintain a canonical modular Markdown handbook with structured metadata,
stable section identifiers, evidence links, applicability, evidence state,
and last-verified information. Separate generic mechanics from active league
values and house rules.

Generate deterministically from the same modules:

- a complete handbook; and
- an always-present core extracted from maintained core sections.

Author the complete handbook first. Prefer including it on every agent run.
Select core-plus-detail only if complete assembled-context measurements and
attention, latency, cost, caching, and behavior evaluations show that full
inclusion is unsuitable. Do not use an arbitrary handbook token threshold.

When core mode is selected, expose detailed modules through ordinary bounded
read-only workspace file access. Do not add a mechanics MCP service, search
index, embeddings, or vector store. Reconsidering that interface requires a
new decision supported by concrete failure evidence.

The deployed agent does not research mechanics on the live web and cannot
rewrite the handbook. Human-directed maintainer sessions use a dedicated
skill for comprehensive preseason audits and focused corrections. They update
canonical modules, evidence, generated artifacts, and tests together, subject
to human review.

Current ESPN state and deterministic legality checks control actual
feasibility. A minor, time-sensitive handbook discrepancy may be adapted
through when intent, outcome, confidence, and authorization remain
substantially unchanged. A material change to player, drop, cost,
transaction, purpose, risk, irreversibility, conduct classification, or
authorization requires approval.

## Consequences

- The agent receives stable, reviewable mechanics without depending on a
  nonexistent authoritative rulebook.
- Full and core artifacts cannot drift independently.
- Context cost and attention are evaluated across the entire prompt.
- File access remains simple and narrow; retrieval infrastructure is avoided.
- Unknowns and contradictions remain visible instead of becoming confident
  generated prose.
- Seasonal maintenance is repeatable but cannot automatically promote
  research to authority.

## Alternatives rejected

- A scraped ESPN corpus as runtime truth.
- One manually maintained giant document.
- A separately generated summary.
- Runtime web search for mechanics.
- Mechanics MCP/search/vector retrieval without demonstrated need.
- Unreviewed automatic seasonal updates.
