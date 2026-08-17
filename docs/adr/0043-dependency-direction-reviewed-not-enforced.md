# ADR 0043: Dependency direction is reviewed rather than enforced

**Status:** Accepted; amends ADR 0002  
**Date:** August 16, 2026

## Context

A workspace makes every member importable from every other, so the dependency
direction in `docs/architecture.md` §4.1 does not enforce itself. ADR 0002
singled out two constraints as enforced automatically: that Events and
reference preparation import no MCP package, and that Fantasy Tools imports
neither ESPN nor Fantasy Data. `docs/testing-strategy.md` §2.2 then carried
them as one of four standing checks.

No such check was ever built. The packages the constraints govern are still
empty, so nothing has been prevented and nothing has been violated.

## Decision

The dependency direction is written guidance, reviewed rather than
machine-checked. No import check is built, and the two constraints stay in
`docs/architecture.md` §4.1 as rules a reviewer applies.

## Consequences

- The three standing checks in `docs/testing-strategy.md` §2.2 are secret
  scanning, lint and format, and type checking.
- A violation is caught in review, by reading the import block of a diff, or
  not at all.
- Separating credentials from the packages that must not hold them rests on
  process isolation and the permissions on the credential bundle under ADR
  0031, which is where it already rested.

## Rationale

An import check would catch both constraints directly, so this is a judgement
about proportion rather than about whether the check would work.

The deployment already separates these processes and already restricts which
of them can read the credential bundle. An import check is a second and weaker
mechanism over a boundary the operating system holds, and it constrains the
module graph rather than the values a function returns, which is what actually
reaches model-visible output.

What made the constraints look larger than the decision behind them was
accumulation. Three documents came to describe the layering as a boundary the
security model depends on, each having read another as settled architecture,
and the language outgrew a choice that was made once and never tested against
a real violation. Recording the reversal in one place is what keeps it from
being rebuilt from the prose.

## Alternatives rejected

- **Build the check.** Nine packages and one maintainer do not need a machine
  to observe an import that a diff shows plainly.
- **Keep the general principle that a structural rule is automated where its
  violation crosses a security boundary.** Stated that way it re-derives the
  check on the next reading, which is how this one arrived.
