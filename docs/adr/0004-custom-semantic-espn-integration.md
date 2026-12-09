# ADR 0004: Build a custom semantic ESPN integration and hide wire details

**Status:** Accepted; fixture form amended by ADR 0044; narrow operations
amended by ADR 0120  
**Date:** July 21, 2026

## Context

ESPN does not offer a stable supported Fantasy developer API for the required private-league behavior. Existing libraries demonstrate useful endpoints and authentication, but the project needs write support, narrow model-facing actions, and isolation from undocumented wire formats.

Allowing a model to issue arbitrary ESPN requests or construct raw transaction payloads would expand the failure and security surface.

## Decision

Build a custom `espn-fantasy` package that owns authentication, ESPN HTTP behavior, parsing, normalized ESPN models, semantic reads/writes, wire payloads, error classification, and redaction.

Use `espn-api` only as a reference implementation, endpoint/view discovery aid, behavioral comparison target, and source of test ideas. Do not couple the permanent domain model to it.

Expose only narrow typed semantic operations to the agent. Every write is discovered from actual ESPN web behavior, captured in sanitized fixtures, modeled with typed schemas, validated, dry-run tested, and released incrementally through a controlled live action.

## Consequences

- Undocumented ESPN changes are isolated in one package.
- The project owns maintenance and current-season verification.
- Credentials and wire payloads remain outside model context.
- Read and write support is progressive and limited to observed league/season behavior.
- The event service and ESPN MCP can reuse exactly the same integration behavior.

## Alternatives rejected

- Generic `send_espn_request` tool.
- Model-authored transaction payloads.
- Tight coupling to `espn-api` as the domain layer.
- Generic multi-platform integration before the personal ESPN use case works.
