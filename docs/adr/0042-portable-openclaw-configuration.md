# ADR 0042: One portable OpenClaw configuration, consumed by NixOS and by an unsupported local run

**Status:** Accepted; extends ADR 0002, constrains ADR 0041, rewrites
`NFR-OPS-002` and `NFR-OPS-008`, adds `NFR-OPS-011`; the local run's support
status is amended by ADR 0052, which is what `NFR-OPS-011` now says; the
development shell and the closure it names replaced by ADR 0053
**Date:** August 16, 2026
**Extends:** ADR 0002
**Relates to:** ADR 0020 (capability surface), ADR 0030 and ADR 0031
(provisioning and deploy), ADR 0041 (Nix closure)

## Context

`docs/architecture.md` §4.3 has listed `openclaw/config/` in the intended
layout since the layout was written, and nothing anywhere defines its content.
`NFR-OPS-002` and `NFR-OPS-008` meanwhile assign OpenClaw configuration and the
stdio MCP command definitions, arguments, and working directories to NixOS.

So the prior state is a contradiction rather than a gap: architecture §6.1
already lists "OpenClaw declarative configuration" under what version control is
authoritative for, while the two requirements make it host configuration. This
decision resolves that disagreement in §6.1's favor and says what the directory
holds.

That has two costs. The model-visible capability surface is the primary control
ADR 0020 relies on — absence from the catalog, not invocation-time denial — and
expressing it as a Nix module makes it neither reviewable in a pull request nor
checkable in continuous integration. And every question about it costs a
deploy: most of the first slice's unresolved work is discovery against the
pinned OpenClaw release rather than fantasy football, and the effective
catalog, the bootstrap caps, MCP child behavior, and context assembly are all
currently observable only on the host.

Nothing else about the runtime is host-shaped. Telegram transport is outbound
long polling with no webhook, so no inbound port, certificate, or public name is
required (`FR-CONV-015`). The released MCP adapters are stdio children with no
listening sockets, the Gateway binds loopback, state is SQLite, and no GPU or
local inference is involved. ESPN credentials are not provisioned at all; they
are entered through Telegram after the agent is running. Application secrets
already reach the host as files under ADR 0031, so their delivery is not the
obstacle either.

The obstacle is only that the agent's configuration is written as the host's.

## Decision

**The repository owns one OpenClaw configuration, under `openclaw/config/`, and
both the deployed host and a local checkout consume it.**

It carries every agent-level fact: the stdio MCP command definitions, their
arguments and working directories, tool filters and the positive allowlist,
per-capability enablement, the pinned bootstrap character caps, Telegram
interaction settings, and model and runtime selection.

It is written to be path-independent. MCP commands resolve console-script entry
points through `PATH` rather than naming absolute store paths, and
installation-state and secret locations are environment values with defaults.
The Nix closure and the development shell both place the workspace's entry
points on `PATH`, so one file serves both without substitution.

NixOS keeps what is genuinely host-level: packages and the pinned OpenClaw
release, service identities, systemd units and their restart behavior, secret
file paths and permissions, log retention, and the ADR 0039 health-collector
timer. It installs the portable configuration and points OpenClaw at it rather
than generating it.

**Running from a local checkout is a real path, and it is deliberately
unsupported.** It exists because the configuration is portable, not because
supporting it was undertaken.

No obligation follows from it. The project owes no compatibility, support,
testing, packaging, or secret-storage accommodation to anything but the owner's
installation. ADR 0002's position survives verbatim — this extends what the
portable seam is used for, not what the project owes — and for the same reason
the local path adds no verification obligation under `docs/testing-strategy.md`
§1 and ADR 0040.

**One configuration, one code path.** Differences between local and deployed
are environment values only. A second configuration, or a local-only branch in
application code, is outside this decision and is the signal that it needs
revisiting rather than extending.

## Consequences

- The capability surface becomes a repository file, so ADR 0020's control is
  diffable in a pull request instead of being observable only after a deploy.
  It becomes *assertable* in continuous integration, which is not the same as
  asserted: no check exists yet, and `docs/testing-strategy.md` §1 decides
  whether one is worth writing rather than this record.
- The first slice's OpenClaw discovery can run before the host exists, which
  removes the deploy from the critical path of answering questions the
  repository cannot answer.
- A configuration error surfaces locally first. The deploy stops being the
  first integration of the configuration with the runtime.
- One shared file means a local-only mistake sits in the path that deploys.
  This is the cost of the decision and the reason the local runner stays thin;
  it is contained by the one-code-path rule rather than by testing.
- Whether the pinned `nix-openclaw` integration can consume a repository-carried
  configuration file, or insists on generating configuration from its own Nix
  options, is **unverified** and decides the mechanism rather than the
  decision. It is recorded against `OQ-OPENCLAW-01` and `AS-NIX-01`. If the
  module insists, the fallback is rendering the portable file through its option
  surface: the file stays authoritative and a translation step is added.
  **Answered at the first pin:** the module's `configFile` option installs an
  existing file, so the fallback is not needed
  (`docs/archive/openclaw-release-pin.md`).
- Path independence constrains ADR 0041's closure. Entry points must be
  reachable on `PATH` rather than referenced at absolute store paths, which is a
  requirement on the packaging rather than a new risk.
- Always-on behavior is not preserved locally. Scheduled work and event polling
  stop with the machine, and no accommodation is made for it.
- **Two installations sharing one ESPN account is a real hazard and is not
  solved here.** ADR 0023's profile and budgets and ADR 0024's cache and
  refresh coordination are all host-local, so concurrent runs coordinate
  nothing: each enforces its own budget and the account sees the sum, from an
  egress address ADR 0023 never validated. Nothing prevents or detects it, and
  avoiding it is the owner's rather than the design's. The same applies to
  Telegram, where two long pollers on one bot token contend for the update
  stream; `NFR-OPS-011` requires a distinct bot instead.
- Publication under `OQ-PUBLISH-01` is what gives this path an audience, but no
  capability waits on publication and none is owed once it happens.

## Alternatives rejected

- **Keeping configuration in NixOS and adding a separate local
  configuration.** Two definitions that must agree, whose drift is invisible
  until a deploy. This is the reasoning ADR 0041 applied to the lockfile, and
  it applies harder here because one of the two definitions is a security
  control.
- **Reproducing the deployed host locally, through Docker or a Nix virtual
  machine.** Docker is already a `docs/product-spec.md` §7 non-goal, and the
  point is to run the agent without the host rather than to simulate the host.
- **Supporting other installations properly** — setup tooling, a compatibility
  commitment, and issue support for other people's environments. That is the
  framework ADR 0002 declined to become, and the obligation is what was
  declined rather than the possibility.
- **Leaving the local run undocumented and letting people infer it.** The
  configuration work is identical either way; only the sentence permitting it
  would be missing, and its absence would be read as a prohibition.
