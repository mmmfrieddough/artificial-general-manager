# ADR 0017: Use OpenAI GPT through the embedded OpenClaw runtime

**Status:** Accepted; model choice amended by ADR 0105  
**Date:** July 26, 2026  
**Supersedes:** ADR 0010

## Context

The product needs one capable model/runtime configuration before implementation
begins. OpenAI GPT and Anthropic Claude are both credible flagship-model
families, but model quality changes quickly and cannot be distinguished
confidently for this exact fantasy-management workload before the product
exists.

Cost is a stronger practical discriminator. The owner already has
subscription-backed access with bounded overage/top-up configuration and does
not want regular API billing to become a large operating expense. Observed
subscription limits and agent efficiency matter more than nominal token
allowances alone.

OpenClaw offers both its embedded agent runtime and native agent harnesses such
as Codex. The native Codex harness is a real, first-class integration, but
Codex owns its thread, compaction, and native execution semantics. That overlaps
with OpenClaw's agent-loop responsibilities and gives this product less control
over prompt assembly and transcript persistence.

The product also needs one replaceable current-fantasy reference at a precise,
non-persistent prompt location. OpenClaw's embedded runtime can inject that
reference ephemerally at outer-turn prompt construction. The native Codex
harness serializes equivalent prepended context into the native turn input,
where it becomes part of Codex-owned thread history. Neither runtime currently
exposes a supported plugin hook that replaces a named context block before
every internal model continuation.

## Decision

Use OpenAI as the initial provider and its current flagship GPT model available
through the pinned OpenClaw release. Run it through OpenClaw's embedded agent
runtime, not the native Codex harness.

Prefer the owner's subscription-backed authentication and allowance. Do not
enable routine API-key fallback initially. Overage/top-up may remain available
as an operator-controlled safety valve, but sustained overage triggers a usage
and product-value review rather than automatic acceptance of a higher monthly
cost. Use OpenClaw's standard reasoning-effort setting for the selected model;
do not tune effort before measured need.

Keep only lightweight provider neutrality:

- model/provider selection remains declarative OpenClaw configuration;
- product code, schemas, tools, prompts, logs, and metrics use generic model
  and provider terminology unless an integration fact is genuinely specific;
- ESPN, event, deterministic-engine, and model-facing semantic APIs do not
  depend on OpenAI-specific payloads or Codex-specific thread concepts; and
- changing providers remains possible without rewriting application-domain
  components.

Do not build, test, document, or optimize an alternative provider path while
the selected configuration is satisfactory. Provider neutrality is a clean
boundary, not a promise of active multi-provider support or portable runtime
semantics.

The current fantasy reference is refreshed once during outer-turn preparation
and remains immutable for all internal model/tool continuations in that turn,
as refined by ADR 0012. Consequential actions still use direct authoritative
tool reads and mandatory pre-write revalidation.

OpenAI documents a 1.05M-token native window for the selected model family, but
OpenClaw's ChatGPT subscription catalog commonly advertises only a 272k active
budget. Plan the initial route around the smaller effective value unless the
live pinned catalog proves otherwise. ADR 0018 governs completed-turn
compaction and task headroom.

The design-time runtime/context evidence is recorded in
`docs/archive/openclaw-model-runtime-and-context.md` and
`docs/archive/openclaw-context-window-and-compaction.md`; both must be
revalidated against the pinned release.

## Consequences

- The first deployment and behavioral evaluation target one concrete provider
  family and one OpenClaw-owned agent loop.
- OpenAI/ChatGPT subscription authentication, unattended VPS renewal, actual
  quota behavior, and the exact pinned flagship model still require a
  deployment smoke test; the provider and runtime choice do not.
- Usage instrumentation must distinguish subscription allowance, overage/API
  spend where observable, turn count, model, context size, and unusually
  expensive workflows.
- The provider decision remains subject to complete assembled-context and
  representative-workflow measurements. Reconsider it if fixed context exceeds
  roughly half of the effective active window or a bounded workflow cannot
  finish with comfortable headroom.
- A provider switch is a deliberate configuration and evaluation project, not
  an automatic fallback path.
- Native Codex improvements do not automatically benefit the product; the
  project favors OpenClaw's prompt/session control over Codex-native thread
  behavior.
- Exact intra-turn replacement of the ambient reference remains future work
  contingent on a supported per-model-call context-transform hook or an
  explicitly accepted OpenClaw patch.

## Alternatives rejected

- Anthropic Claude as the initial provider. It remains technically viable, but
  no demonstrated product-specific quality advantage outweighs the selected
  GPT subscription economics and observed usage efficiency.
- Native Codex as the OpenClaw agent runtime. It overlaps OpenClaw's agent loop,
  owns thread/compaction behavior, and cannot preserve the required ephemeral
  current-reference placement cleanly.
- Active multi-provider support and automatic provider fallback. This adds
  integration and evaluation work without a current user problem.
- Custom provider-neutral orchestration. OpenClaw already owns model access and
  agent-loop behavior.
- Routine API billing from the start. It weakens the desired bounded-cost
  operating model before real usage is known.
- Custom reasoning-effort tuning before measurement.
