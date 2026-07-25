# ADR 0012: Inject a replaceable current fantasy reference on every run

**Status:** Accepted  
**Date:** July 25, 2026

## Context

A human fantasy manager carries broad current knowledge without knowing in
advance which fact will matter. An agent cannot reliably request every relevant
fact on demand because it may not know what to investigate. Appending repeated
snapshots to conversation history would create stale duplicates, waste
context, pollute memory/compaction, and make source authority unclear.

The product therefore needs current factual orientation on conversations,
schedules, events, callbacks, and isolated workflows without elevating external
data to instruction trust.

## Decision

Before every agent run, assemble one latest-available current fantasy reference
and place it after completed conversation history but before the latest
triggering input.

The reference:

- is replaceable runtime input, not a transcript message, rules file, memory,
  or compaction source;
- is immutable during one inference and may refresh between runs;
- contains compact English hard facts, attributed source text, and approved
  deterministic calculations, not LLM-generated summaries;
- treats all external content as delimited lower-trust data;
- emits each raw fact from one canonical record and avoids duplicate prompt
  views;
- orders blocks from slow-changing configuration to volatile state and a final
  freshness/exceptional-health ledger;
- uses a real cache boundary where the verified runtime supports one; and
- applies deterministic, observable relevance, materiality, retention, and
  omission rules.

Routine fetch timestamps remain telemetry. Genuine provider update times may
be shown. For ESPN projections, optional local state contains only the last
full-precision value and the nullable time a different value was first
observed. Clean startup without this state is required.

The exact retained field contract lives in `docs/product-spec.md` §5.4.1. The
exact OpenClaw insertion and cache mechanism remains an implementation-blocking
open question rather than an assumed capability.

## Consequences

- The agent receives broad current orientation without having to trigger a
  discovery lookup.
- Current facts stay out of conversation memory and summarization.
- Canonical data models and deterministic rendering become explicit product
  boundaries.
- Prompt size, cache reuse, omitted records, freshness, and representative
  behavior must be measured.
- Workflow tools remain necessary for detailed current-state reads,
  deterministic searches, and pre-write revalidation.
- Cached state must be clearly marked; failed refresh cannot silently erase a
  usable projection.

## Alternatives rejected

- Purely on-demand lookup for all background context.
- Repeatedly appending snapshots to the transcript.
- Storing live fantasy facts in memory or compaction summaries.
- Treating the reference as a high-trust rules file.
- LLM-generated ambient summaries.
- Duplicating facts across several prompt-oriented datasets.
- Keeping speculative integrations in a generic “on demand” bucket.
