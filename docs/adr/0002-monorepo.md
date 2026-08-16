# ADR 0002: Use one monorepo with independently packageable components

**Status:** Accepted; portable seam extended to an unsupported local run by ADR 0042  
**Date:** July 21, 2026

## Context

ESPN response changes can affect normalized models, MCP schemas, event watchers, fixtures, tests, skills, and calculations together. Multiple repositories would add coordination and versioning work before an external consumer exists.

The ESPN integration should nevertheless remain clean enough to extract or publish later.

## Decision

Keep application packages, event services, OpenClaw configuration/workspace, infrastructure, fixtures, documentation, and root tooling in one repository.

The repository is intended to become public. It is a product with one
installation rather than a framework with one user: no compatibility is owed
to anyone else, but the portable/installation seam defined by ADR 0014 is
maintained regardless, because its value is present-tense data-lifecycle
discipline rather than speculative portability. ADR 0031 keeps all
installation-specific values and secret material outside the repository so
that publication requires no disentangling.

Maintain independent Python package boundaries for:

- `espn-fantasy`;
- `espn-fantasy-mcp`;
- `fantasy-data`;
- `fantasy-data-mcp`;
- `fantasy-engine`;
- `fantasy-tools-mcp`;
- `fantasy-state`;
- `fantasy-reference`;
- `fantasy-events`.

Each subproject must remain independently testable and packageable. Cross-cutting changes may land atomically with fixtures, contracts, tests, skills, and documentation.

## Consequences

- One change can update ESPN parsing, event behavior, tool schemas, and skills coherently.
- CI and dependency tooling can be shared.
- Package dependency rules are still required to prevent wire details and
  credentials from leaking across boundaries. A workspace makes every member
  importable from every other, so the rules do not enforce themselves. The two
  whose violation would move credentials or provider wire details across a
  boundary the security model depends on are enforced automatically; the rest
  of the dependency direction is written guidance in `docs/architecture.md`
  §4.1. Full layered enforcement was judged disproportionate for nine packages
  with one maintainer.
- Publication/extraction of ESPN packages is deferred until an actual external consumer exists.

## Alternatives rejected

- Multiple Git repositories initially.
- Early generic multi-platform fantasy abstractions.
- A single undifferentiated application package.
