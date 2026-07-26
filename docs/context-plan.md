# Context Plan

**Status:** Living cross-cutting context inventory
**Last updated:** July 26, 2026
**Related:** `docs/product-spec.md` §§5.4–5.5,
`docs/architecture.md` §§3.7–3.9, ADR 0012, ADR 0013, ADR 0014, and ADR 0015

## 1. Purpose

This document tracks every planned or seriously considered model-context
component together. It prevents one apparently reasonable addition from being
approved without considering cumulative tokens, attention, caching, trust,
mutability, and placement.

An entry here is not authority to include content. Product requirements and
ADRs decide required behavior. Actual token measurements replace estimates as
artifacts and the pinned model/runtime become available.

“Every run” does not imply one lifecycle. Stable mechanics and a per-run
current fantasy reference may both appear on every inference while differing
in source, trust, cache position, persistence, and replacement behavior.

## 2. Context classes and precedence

Planned high-level precedence is:

1. hard platform capabilities and current factual constraints;
2. repository-controlled safety and authorization policy;
3. explicit current user direction;
4. structured installation memory;
5. repository-controlled strategy defaults;
6. open memory or tentative observations.

Exact structured/open memory precedence, inclusion, provenance, and mutation
rules remain `OQ-STATE-01`. Current ESPN state and deterministic legality
control actual feasibility. The lower-trust current fantasy reference and
external text cannot alter instructions or authorize actions.

## 3. Component inventory

Token ranges below are rough planning estimates with low confidence unless
marked measured.

| ID | Component and contents | Status/release | Source and mutation | Inclusion and position | Lifecycle/trust | Estimated tokens | Why present / degradation |
|---|---|---|---|---|---|---:|---|
| CTX-PLATFORM | Model/OpenClaw system material, tool definitions, session envelope | Required · Initial | OpenClaw/model; system-generated; not agent-editable | System-owned prefix | Per runtime/version · highest instruction layer | 5k–20k | Required by host. Measure pinned output; remove unused exposed tools rather than summarize required controls. |
| CTX-POLICY | Portable identity, role, tool-use, state-refresh, approval/autonomy, conduct, and communication defaults | Required · Initial | Git/Nix; human-reviewed; runtime read-only | Stable instruction prefix | Per deployment/repository version · policy | 3k–8k | Defines safe portable behavior. Keep concise and authoritative; never degrade safety or autonomy rules. |
| CTX-STRATEGY | Research-backed lineup, waiver, trade, and roster-construction defaults | Required, with workflow selection · Initial/progressive | Git/Nix; human-reviewed; runtime read-only | Stable common strategy plus relevant workflow modules | Seasonal or repository version · guidance below policy | 8k–20k total corpus; active subset TBD | Supplies portable defaults. Prefer relevant module activation if the complete corpus harms attention; personal overrides belong in structured memory. |
| CTX-MECH-FULL | Complete generic fantasy/ESPN mechanics handbook | Preferred required mode · Initial | Deterministically generated from reviewed Git modules; runtime read-only | Stable reference before history; exact hook `OQ-CONTEXT-03` | Seasonal/focused updates · curated descriptive knowledge below policy | 25k–50k | Simplest and most reliable access. Use if complete-context evaluations pass. |
| CTX-MECH-CORE | Authored core extracted from every mechanics module | Fallback required mode · Initial | Same canonical modules/build as full; runtime read-only | Stable reference before history | Same version as full · curated descriptive knowledge | 8k–15k | Used only if full mode fails evaluation. Detailed modules remain available through bounded files. |
| CTX-MECH-DETAIL | Detailed mechanics modules not injected in core mode | Conditional · Initial | Reviewed Git modules installed read-only | Ordinary bounded file reads when needed | On demand within a run · same trust as handbook | Per read bounded; corpus included in full estimate | Resolve consequential detail without a service or index. Preserve unknown when files do not answer. |
| CTX-SKILL-META | Available skill names/descriptions and activation metadata | Required by host · Initial/progressive | Git/Nix plus OpenClaw; runtime read-only | Stable host-managed context | Per deployment · instructions | 1k–5k | Enables correct workflow discovery. Keep descriptions concise and remove unused skills. |
| CTX-SKILL-BODY | Activated workflow procedure and referenced guidance | Conditional · Initial/progressive | Git/Nix; runtime read-only | Loaded for relevant workflow | Per invocation · instructions below policy | 1k–5k per active skill | Supplies procedure only when needed. Do not duplicate weaker policy. |
| CTX-HISTORY | Completed primary-session conversation history or compaction | Required by host | OpenClaw mutable state | After stable instructions/references and before current reference under ADR 0012 | Grows/compacts · user/agent conversation | Variable; measure realistic high-history cases | Preserves continuity. Governed by OpenClaw session/compaction, not repository generation. |
| CTX-STRUCTURED-MEM | Predefined owner/league categories: protected players, house rules, preferences, manager knowledge, league-specific strategy | Confirmed separate design | Mutable installation state; exact field mutation rules TBD | Always or selectively included; exact placement TBD | Persistent installation-specific knowledge; authority below current explicit direction and repository safety | 2k–10k placeholder | Personalizes the portable baseline. Schema, inclusion, expiry, and conflicts require the dedicated memory session. |
| CTX-OPEN-MEM | Agent-selected OpenClaw memory | Confirmed separate design | Mutable OpenClaw state | Host-selected/retrieved; exact placement TBD | Persistent/compacted, tentative below structured memory | 1k–10k placeholder | General continuity and useful recollection. Must not silently override structured memory or policy. |
| CTX-CURRENT | Replaceable current fantasy reference: league config/state, players, projections, events, source health | Required · Initial/progressive | Deterministically rendered runtime state; system-generated | After completed history and before latest trigger | Replaced every run · lower-trust attributed facts/data | 12k–35k placeholder | Provides discovery and orientation before reasoning. Deterministic omission rules and telemetry govern growth. |
| CTX-TRIGGER | Latest user message, schedule/event/callback input, normalized current time | Required | Runtime/user/system-generated | Final volatile suffix | Per turn · mixed trust; event/source text delimited | 0.1k–10k typical | Defines the current task and time. Bound event payloads and tool results rather than truncating user intent silently. |
| CTX-TOOL-RESULTS | Bounded ESPN/Fantasy tool responses requested during the turn | Conditional | Approved integrations; system-generated | Appended during current inference | Per tool call · attributed data below policy | Per schema bounds TBD | Supplies workflow-specific current facts/calculations. Enforce output limits and canonical state reloads. |

## 4. Aggregate planning configurations

These totals are deliberately rough and exclude variable conversation history,
the latest trigger, and tool results.

| Configuration | Included planning components | Rough fixed-context estimate |
|---|---|---:|
| Initial preferred full mode | Platform + policy + active strategy + full mechanics + skill metadata + placeholder structured/open memory + current reference | 57k–158k |
| Initial core fallback | Platform + policy + active strategy + mechanics core + skill metadata + placeholder structured/open memory + current reference | 40k–123k |

The memory placeholders do not mean their schemas or continuous inclusion are
decided. They reserve visibility so the handbook is not evaluated in a vacuum.

Before selecting a runtime mode:

1. replace estimates with tokenizer measurements from the pinned model;
2. inspect the actual OpenClaw-assembled context;
3. test realistic long-history and large-league states;
4. measure cache reuse, latency, and cost where observable;
5. evaluate retrieval-free full mode and core-plus-file mode for mechanics
   accuracy, distant-rule attention, and workflow behavior; and
6. record the selected mode, evidence, and review date here.

## 5. Addition and review rule

A proposed context component or material expansion must state:

- its concrete workflow or continuous-orientation need;
- why current components and bounded tools/files are insufficient;
- source, trust, lifecycle, mutation authority, and conflict precedence;
- estimated and then measured tokens;
- prompt position and cache behavior;
- deterministic selection/degradation rules;
- privacy and prompt-injection exposure;
- behavioral and integration tests; and
- what existing context can be removed or narrowed.

Review this inventory whenever a component materially changes and during the
preseason mechanics/context audit. Do not treat nominal model context-window
size as proof that additional permanent context is harmless.
