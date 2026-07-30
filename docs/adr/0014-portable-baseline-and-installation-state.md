# ADR 0014: Separate the portable repository baseline from installation state

**Status:** Accepted
**Date:** July 26, 2026
**Supersedes:** ADR 0007

## Context

ADR 0007 placed preferences, protected players, and declarative league notes
in Git. That makes one owner's or league's changing information part of the
portable product and gives it the wrong lifecycle. The repository should be
usable in another league without replacing committed personal data.

The distinction is not objective versus subjective. The project intentionally
contains opinionated strategy, conduct, safety, and autonomy decisions.

## Decision

The repository contains the portable product baseline: reusable behavior,
mechanics, researched strategy, safety and conduct policy, skills, schemas,
procedures, scheduling policy, a non-exhaustive baseline catalog of job
purposes, and defaults intended to apply across installations and leagues.
Concrete league-season jobs and their times are mutable installation state,
not portable repository declarations.

Owner-, league-, player-, manager-, season-, and situation-specific knowledge
belongs in mutable installation state. This includes protected players,
targets and avoidances, house rules, league conventions, manager
observations, personal tactical preferences, and league-specific strategy
overrides.

Use this classification test:

> If another person cloned the repository for a different league, should the
> item remain an appropriate product default?

The autonomous-write allowlist remains version-controlled because it defines
the portable safety and authority envelope and must not be self-modifiable by
the deployed agent.

Installation memory will have two forms:

- structured owner/league memory with predefined categories; and
- one small open agent-managed `MEMORY.md` through the selected OpenClaw
  facility.

Structured-memory schemas, mutation rules, provenance, expiry, inclusion, and
backup behavior require a dedicated design. ADR 0019 defines the open-memory
file, inclusion policy, authority boundary, and prohibition on dated journals.
Open memory must not silently override structured memory or repository safety
policy.

Repository-controlled paths are read-only to the deployed agent. The owner
may directly change the canonical repository or direct a separate maintenance
agent to prepare a reviewed change. Do not patch installed canonical files to
store local state.

Shared canonical/cache state and operational Fantasy Events state remain in
SQLite under the ownership split established by ADR 0024. Mutable OpenClaw
state, structured memory, curated `MEMORY.md`, auth, and other installation
data are backup/restore material. A fresh rebuild remains functional from the
portable baseline even when prior memory is unavailable.

## Consequences

- The repository is portable across users and leagues.
- Personal and league knowledge can evolve conversationally without dirtying
  Git or becoming a product default.
- Loss of mutable backup can lose personalization while preserving a
  functioning fresh assistant.
- Runtime file ownership and memory backup become explicit implementation
  responsibilities.
- Structured memory needs a separate focused design before protected-player
  or house-rule behavior is considered complete.
- Open memory remains intentionally sparse rather than becoming a parallel
  operational or transcript store.

## Alternatives rejected

- Version-controlling preferences, protected players, house rules, or league
  notes.
- Treating all subjective material as mutable; portable strategy and policy
  remain version-controlled.
- Letting the deployed agent mutate its repository baseline or autonomy
  envelope.
- Using installed repository files as an ad hoc local configuration store.
