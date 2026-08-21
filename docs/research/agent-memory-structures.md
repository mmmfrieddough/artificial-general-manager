# Structured agent-memory evidence

**Status:** Design-time evidence; revalidate against the pinned release  
**Checked:** July 30, 2026  
**Related:** ADR 0013, ADR 0018, ADR 0019, ADR 0027, `OQ-STATE-01`,
`OQ-STATE-02`, `OQ-STATE-04`, and `OQ-CONTEXT-03`

## 1. Prior art for schema-shaped agent memory

The "form the agent fills out" concept exists in two established forms.

**Letta/MemGPT memory blocks.** Labeled, described, size-limited blocks pinned
to the context window. The agent edits block contents through
`core_memory_append` and `core_memory_replace`. Default blocks are `human`
(user information and preferences) and `persona` (agent self-concept). The
agent edits contents but does not create or delete blocks; block definitions
come from the creating API.

**Mastra working memory with schema.** A JSON Schema (Zod, Valibot, ArkType)
defines exact fields and types. The agent sees and updates memory as a JSON
object matching that schema through a `setWorkingMemory` tool. Fields may be
strings, numbers, booleans, enums, arrays, or nested objects. The agent cannot
add or remove fields, only modify defined ones. Updates use merge semantics, so
partial writes preserve unlisted fields. A Markdown-template alternative offers
freeform storage with replace semantics instead.

Mastra's schema mode is the closest existing implementation of typed,
non-restructurable agent memory.

Evidence:

- [Letta memory blocks](https://www.letta.com/blog/memory-blocks/)
- [Letta core memory](https://docs.letta.com/guides/ade/core-memory/)
- [Mastra working memory](https://mastra.ai/docs/memory/working-memory)

## 2. Rejected: MCP knowledge-graph memory

The reference MCP memory server stores entities, relations, and observations in
a local JSONL knowledge graph, with tools to create entities and relations, add
observations, and search. The shape is a graph rather than a form, and adopting
it would add a fourth agent-facing MCP against ADR 0024 plus a general-purpose
mutation surface against ADR 0020.

Evidence:

- [Knowledge Graph Memory Server](https://github.com/modelcontextprotocol/servers/tree/main/src/memory)

## 3. OpenClaw has no typed-field memory

The memory configuration reference exposes search providers, backends, QMD
settings, dreaming, indexing, and multimodal options. It contains no schema,
template, or field-constraint facility. Typed, locked memory fields would be
custom work for this product, and no existing agent-facing MCP domain could
host the write tool: Fantasy Tools MCP is defined as pure, holding no state and
requiring every input to be passed explicitly.

Notable defaults that must be configured rather than assumed:

- `memory.search.provider` defaults to `"openai"`. Keyword-only operation
  requires explicit configuration; it is not the default.
- `plugins.entries.memory-core.config.dreaming.enabled` defaults to `true`.
  Dreaming must be positively disabled, not merely left alone. Earlier project
  evidence describing dreaming as opt-in was incorrect.

Evidence:

- [Memory configuration reference](https://docs.openclaw.ai/reference/memory-config)

## 4. `USER.md` is OpenClaw's built-in directive layer

OpenClaw's user model is a compact profile layer distinct from `MEMORY.md`.

Format is imperative directives carrying metadata:

```md
<!-- observed: YYYY-MM-DD | status: active -->

- Always ...
```

Documented properties:

- entries begin with an imperative verb and hold one behavioral instruction;
- `observed:` records the date and `status:` is `active` or `superseded`;
- changed preferences are superseded in place, with the superseded entry kept
  adjacent to its replacement so the current directive is unambiguous;
- the file loads at session start under a deliberately smaller bootstrap budget
  than other workspace files;
- the agent edits it through ordinary conversational requests; and
- guidance is explicitly anti-accumulation: store only details that improve
  assistance, and do not turn the file into a dossier.

The documented division of responsibility is that `USER.md` holds stable
preferences and context affecting how the agent acts, while `MEMORY.md` holds
durable facts and lessons. The upstream phrasing calls the latter "without
behavioral impact," which is imprecise—every included token affects behavior.
The operative distinction is grammatical mood and authority: a directive is
complied with, an observation is weighed. ADR 0027 adopts that reading.

Evidence:

- [Memory overview](https://docs.openclaw.ai/concepts/memory)
- [User model](https://docs.openclaw.ai/concepts/user-model)

## 5. Bootstrap budgets are enforced by truncation

Bootstrap injection is capped by character budgets:

- `agents.defaults.bootstrapMaxChars` caps an individual injected file.
  Documented default 20,000 characters, roughly 5,000 tokens.
- `agents.defaults.bootstrapTotalMaxChars` caps total bootstrap injection.
  Documented defaults differ across sources—60,000 characters in one and
  150,000 in another—so the effective value is version-dependent and must be
  pinned rather than inherited.

When a bootstrap file exceeds its computed budget the on-disk file remains
intact and the copy injected into model context is truncated. This section
originally recorded that as silent and without a user-visible warning; against
the pinned release it is not.
`docs/research/openclaw-assembled-context-and-route-budget.md` §4 observed the
injected copy carrying a notice section, an inline marker at the cut, a
re-injected policy digest, and an accounting line, under a
`bootstrapPromptTruncationWarning` that defaults to `always` and can be turned
off. Open upstream issues track this behavior for
`IDENTITY.md`, `USER.md`, and `MEMORY.md`, and separately for `MEMORY.md`
alone. A further issue reports bootstrap files being re-injected every turn.

`/context list`, `/context detail`, and `openclaw doctor` expose raw versus
injected sizes and truncation status, making the condition observable and
therefore assertable.

Consequences for this product:

- Curated memory files sit far below the per-file cap and are not at risk
  individually.
- The **total** cap covers every bootstrap file together and is a hard
  constraint on ADR 0013's preferred full mechanics-handbook inclusion. This is
  the concrete mechanism behind the existing warning that generic bootstrap
  truncation is not an acceptable substitute for a verified injection hook.
- Silent truncation is the wrong failure mode for memory and directives. The
  design must stay comfortably under both caps rather than treat them as
  backstops.

Evidence:

- [Token use and costs](https://docs.openclaw.ai/reference/token-use)
- [Issue #17556: bootstrap files silently truncated](https://github.com/openclaw/openclaw/issues/17556)
- [Issue #71782: `MEMORY.md` truncation drops context](https://github.com/openclaw/openclaw/issues/71782)
- [Issue #67419: bootstrap files re-injected every turn](https://github.com/openclaw/openclaw/issues/67419)

## 6. Pinned-release validation

Before enabling memory writes:

1. Confirm whether a supported setting disables dated notes. Prefer it over
   filesystem denial; record which mechanism is in force.
2. Confirm dreaming and the `session-memory` hook are positively disabled.
3. Record the effective `bootstrapMaxChars` and `bootstrapTotalMaxChars` and
   pin both explicitly.
4. Capture raw versus injected sizes for every bootstrap file and assert they
   are equal, proving no truncation.
5. Confirm `USER.md` loads, is agent-editable, and that supersede-in-place
   edits preserve unrelated entries.
6. Confirm keyword-only memory configuration issues no embedding request.
