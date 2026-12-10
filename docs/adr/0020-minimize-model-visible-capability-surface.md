# ADR 0020: Minimize the deployed agent's model-visible capability surface

**Status:** Accepted; amended by ADR 0049 for the workspace-scoped memory
write path; the skill allowlist extended and the memory retrieval tools removed
by ADR 0059; one repository-shipped plugin admitted by ADR 0064; the minimal
catalog confined to what lies outside the fantasy game by ADR 0120  
**Date:** July 27, 2026  
**Amended:** August 24, 2026. Scoped the instruction consequence to what this
project writes. The decision is unchanged.

## Context

OpenClaw can combine built-in tools, plugin tools, skills, filesystem access,
runtime permissions, approvals, and sandboxing. A capability that remains
model-visible but fails only at invocation still consumes context, invites
failed calls, and requires instructions explaining a feature the product does
not support.

This is a purpose-built fantasy manager, not a general coding or personal
assistant. It needs a small set of semantic fantasy operations and bounded
knowledge paths. It does not need to discover, administer, extend, or rewrite
its own environment.

Filesystem permissions and sandboxing remain important, but they answer what
a visible capability can affect. Tool and skill exposure separately determine
what the model sees and attempts to use.

## Decision

Treat absence from the model-visible catalog as the primary control for
unsupported capabilities:

> A prohibited capability must be absent from the deployed agent's effective
> model-visible tool and skill catalog, not merely rejected when invoked.

Start from the smallest compatible OpenClaw tool profile and apply a positive
per-agent allowlist for only:

- approved, typed ESPN and Fantasy Tools operations;
- the selected bounded mechanics access path, if full-handbook inclusion is
  not used;
- the deliberately retained `MEMORY.md` operations; and
- minimal session or communication facilities proven necessary for the
  supported runtime path.

Use explicit denials as defense in depth for dangerous groups and accidental
configuration drift, not as the main way to carve a purpose-built agent out
of a broad coding profile. In particular, normal fantasy turns must not expose
generic shell/elevated execution, generic filesystem mutation, gateway or
configuration administration, self-update, browser, web search, tool-catalog
search, skill workshop/creation, plugin administration, subagent/swarm
creation, or other unapproved extension mechanisms.

Apply the same positive-selection rule to plugins and skills. Do not enable a
plugin merely because one of its capabilities might be useful; enable only
reviewed required plugins, and expose only the project skills assigned to this
agent. Repository/Nix configuration, not the deployed model, owns these
allowlists.

Do not enumerate absent facilities in the ordinary agent instructions this
project writes. Instructions should describe the supplied purpose-built
capabilities and behavioral boundaries. The model may know that OpenClaw
supports other features in general, but it receives no callable schema for
them.

Tool policy is the first layer. Filesystem ownership, sandboxing, service
identity, credential isolation, network policy, and runtime permission checks
remain independent backstops. A permission or approval failure is not an
acceptable substitute for removing an unsupported tool schema.

Verify the effective catalog in the actual pinned runtime, provider, agent,
channel, and sandbox combination. Release tests must inspect prompt/context
diagnostics and tool discovery, assert that every prohibited tool and skill is
absent, and separately exercise representative negative operations as defense
in depth.

## Consequences

- Tool-schema and skill-description context stays small and task-relevant.
- The agent should not waste turns calling deliberately unusable tools.
- The operating instructions this project writes do not become a catalog of
  unavailable OpenClaw features; the release's own assembled prompt sections
  are outside that.
- Adding a tool, skill, or plugin is a reviewed capability and context change,
  not an incidental installation detail.
- Exact effective-policy behavior remains a pinned-version contract because
  global, provider, agent, channel, plugin, and sandbox filtering can interact.
- Runtime permissions and sandboxing are still necessary even though most
  prohibited operations are invisible to the model.

## Alternatives rejected

- Starting from a broad coding/personal-assistant profile and relying mainly
  on a growing deny list.
- Leaving tools visible and relying on invocation-time permission denial or
  human approval.
- Explaining every unavailable tool in `AGENTS.md`.
- Allowing tool search, skill creation, or plugin administration as a generic
  escape hatch for missing capabilities.
- Treating filesystem permissions alone as the agent capability model.
