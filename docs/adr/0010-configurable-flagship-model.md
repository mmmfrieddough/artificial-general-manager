# ADR 0010: Use a configurable flagship model through OpenClaw

**Status:** Superseded by ADR 0017
**Date:** July 21, 2026

## Context

Fantasy analysis benefits from strong reasoning, while early optimization for model cost would complicate evaluation before real usage is measured. Model availability, subscription authentication, quotas, and quality change over time.

## Decision

Use a flagship reasoning model for substantive fantasy work initially where practical. Keep provider/model selectable through OpenClaw configuration and user model controls. Prefer subscription-backed usage if reliable, instrument usage before considering smaller models, and defer an optional API-key fallback.

Do not build custom provider-neutral orchestration. ESPN, engine, and event code must remain independent of the selected model.

## Consequences

- Initial reasoning quality is prioritized over premature cost optimization.
- The exact model, provider, API fallback, and monthly ceiling remain open and must be validated at implementation time.
- Candidate names in the historical design are not permanent requirements.
- Model changes require relevant agent-behavior evaluations but not application-domain rewrites.

## Alternatives rejected

- Prematurely routing substantive work to smaller models solely for cost.
- Embedding provider-specific orchestration in fantasy services.
- Treating one historical model name as a permanent architecture constraint.
