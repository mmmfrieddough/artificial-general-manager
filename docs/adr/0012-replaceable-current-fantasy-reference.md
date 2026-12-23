# ADR 0012: Inject a replaceable current fantasy reference on every outer turn

**Status:** Accepted  
**Amended by:** ADR 0075, ADR 0079, ADR 0110 for where the reference sits, ADR 0114 for the projection history every installation keeps, ADR 0139 for reading the reference from the recorder's history, ADR 0158 for rendering it ahead of the turn  
**Date:** July 25, 2026
**Refined:** July 26, 2026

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

Before every outer agent turn, read the latest available canonical source
state, assemble one current fantasy reference, and place it after completed
conversation history but before the latest triggering input. “Outer turn”
means one user-, schedule-, event-, callback-, or isolated-workflow-triggered
agent invocation. Internal model continuations after tool calls remain part of
that same outer turn.

The reference:

- is replaceable runtime input, not a transcript message, rules file, memory,
  or compaction source;
- is immutable throughout one outer turn, including internal model
  continuations after tool calls, and refreshes before the next outer turn;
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

The canonical source can continue to update independently while a turn is in
progress. That does not mutate the already assembled model context. When a
workflow needs newer detail during the turn, it reads the authoritative source
through a semantic tool. Every write still performs direct pre-write
revalidation.

The exact retained field contract lives in `docs/product-spec.md` §5.4.1. The
exact OpenClaw insertion and cache mechanism remains an implementation-blocking
open question rather than an assumed capability.

OpenClaw's embedded runtime internally transforms context before each model
submission, but the current supported plugin API does not expose a modifying
per-model-call context-transform hook. `before_prompt_build` is an outer-turn
hook, while model-input hooks are observational. Tool-result middleware could
append a newer version after a tool call, but it cannot replace the older
ambient block already active in the turn. The product therefore does not
implement that approximation initially. Exact intra-turn replacement is
planned future work only if the pinned runtime exposes a supported hook or the
owner explicitly accepts maintaining a small OpenClaw patch.

The design-time evidence is recorded in
`docs/archive/openclaw-model-runtime-and-context.md` and must be revalidated
against the pinned release.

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
- Ambient orientation can become stale during a long-running turn. No
  consequential action may treat it as a substitute for decision-relative
  freshness or pre-write revalidation.
- Cached state must be clearly marked; failed refresh cannot silently erase a
  usable projection.

## Alternatives rejected

- Purely on-demand lookup for all background context.
- Repeatedly appending snapshots to the transcript.
- Appending versioned snapshots to tool results as an approximation of true
  replacement.
- Storing live fantasy facts in memory or compaction summaries.
- Treating the reference as a high-trust rules file.
- LLM-generated ambient summaries.
- Duplicating facts across several prompt-oriented datasets.
- Keeping speculative integrations in a generic “on demand” bucket.
