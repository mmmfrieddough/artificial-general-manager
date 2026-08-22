# OpenClaw model runtime and dynamic-context evidence

**Status:** Design-time evidence; revalidate against the pinned release  
**Checked:** July 26, 2026  
**Related:** ADR 0012, ADR 0017, `OQ-CONTEXT-01`, `OQ-CONTEXT-05`, and
`AS-OPENCLAW-04`

## 1. Questions investigated

This investigation addressed:

1. whether the product should use OpenClaw's embedded agent runtime or its
   native Codex harness for GPT;
2. whether a replaceable current-fantasy reference can remain outside
   transcript history;
3. whether the same reference can be reread and replaced before every internal
   model continuation after a tool call; and
4. whether a supported simpler hook exists for that stronger freshness
   guarantee.

This evidence does not establish the behavior of the eventual pinned release,
unattended subscription authentication on the VPS, actual subscription quotas,
or comparative GPT-versus-Claude quality for this product.

## 2. Findings

### 2.1 Embedded OpenClaw and native Codex own different session boundaries

OpenClaw's agent-harness documentation describes a native harness as the
low-level executor for a prepared turn and specifically identifies native
coding-agent servers that own threads and compaction as a harness use case. In
native Codex mode, Codex owns the native thread ID, resume behavior, compaction,
and app-server execution while OpenClaw keeps a compatibility transcript.

Evidence:

- [OpenClaw agent-harness documentation](https://docs.openclaw.ai/plugins/sdk-agent-harness)
- [OpenClaw Codex-harness runtime documentation](https://docs.openclaw.ai/plugins/codex-harness-runtime)

Consequence: the Codex harness is a real supported integration, not a legacy
mode, but it gives Codex ownership of precisely the thread/context lifecycle
that this product needs OpenClaw to control.

### 2.2 Embedded prompt prepending is ephemeral; native Codex receives text

In the embedded runner, OpenClaw's model-boundary transform temporarily changes
the active prompt submitted to the model while preserving transcript prompt
text. In the Codex harness, the prepared prepend/current prompt/append material
is serialized into the native `turn/start` input.

Evidence:

- [Embedded runner model-boundary implementation](https://github.com/openclaw/openclaw/blob/main/src/agents/embedded-agent-runner/run/attempt.llm-boundary.ts)
- [Codex run-attempt behavior test](https://github.com/openclaw/openclaw/blob/main/extensions/codex/src/app-server/run-attempt.test.ts)

Consequence: embedded OpenClaw can support a turn-start ambient block without
making that block an OpenClaw transcript message. Equivalent material sent to
native Codex becomes native-thread input and is consequently subject to
Codex-owned history and compaction.

### 2.3 The public prompt hook is outer-turn scoped

The supported `before_prompt_build` hook can prepend or append context during
prompt construction. Model-input hooks are observation surfaces, not a
supported modifying full-context hook before each internal model call.
Context-engine assembly similarly occurs outside the inner prompt/tool
continuation loop.

Evidence:

- [OpenClaw plugin-hook documentation](https://docs.openclaw.ai/plugins/hooks)
- [OpenClaw Plugin SDK overview](https://docs.openclaw.ai/plugins/sdk-overview)

Consequence: a plugin can reread the source and build the ambient reference at
the beginning of every outer turn. The captured string is reused during that
turn; rereading the source file elsewhere does not alter tokens already
assembled for later internal continuations.

### 2.4 No simple supported exact intra-turn replacement hook exists

A proposed `transform_context` hook described the missing capability directly:
existing hooks are one-shot, observation-only, or per-message, while the
proposed hook would run before every LLM call and replace the full message
array. The pull request was closed rather than merged, and the current public
hook catalog does not expose that capability.

Evidence:

- [Closed OpenClaw `transform_context` proposal](https://github.com/openclaw/openclaw/pull/57585)
- [Current OpenClaw plugin-hook catalog](https://docs.openclaw.ai/plugins/hooks)

Consequence: exact replacement of a named ambient block before every internal
model continuation requires either a future supported hook or a maintained
OpenClaw patch/fork.

### 2.5 Tool-result middleware is an approximation, not replacement

OpenClaw exposes trusted runtime-neutral tool-result middleware that can
transform a tool result before it is returned to the model. It could reread the
source after each tool and append a versioned update.

That does not remove the older turn-start ambient block from the active
context. The model would see both versions and need a latest-version-wins
instruction. Persistence filtering could reduce durable transcript pollution
in the embedded path, but it would not produce the requested single replaceable
slot.

Evidence:

- [OpenClaw tool-result middleware contract](https://docs.openclaw.ai/plugins/sdk-agent-harness#tool-result-middleware)
- [OpenClaw tool-result persistence documentation](https://docs.openclaw.ai/plugins/hooks#tool-result-persistence)

Consequence: the initial product rejects middleware-based snapshot appends.

## 3. Accepted product interpretation

- The canonical source of current fantasy data may update continuously or
  between any two tool calls.
- Each outer agent turn reads that source during prompt preparation and gets
  one immutable ambient snapshot.
- Internal model submissions after tool calls reuse that snapshot.
- A workflow uses semantic tools when it needs newer or more detailed
  decision-relevant facts.
- Every write performs authoritative pre-write revalidation regardless of
  ambient-context age.
- The next outer trigger receives a newly rendered snapshot.

No runtime can change the context of an inference already in progress. The
strongest meaningful future guarantee is therefore replacement immediately
before each subsequent model submission, not during uninterrupted model
generation.

## 4. Revalidation triggers

Repeat this investigation when:

- pinning or upgrading OpenClaw;
- the public hook catalog adds a modifying per-model-call context hook;
- the Codex harness changes prompt-prepend persistence or native-thread
  ownership;
- subscription-backed embedded GPT authentication changes;
- context cost or observed stale-snapshot behavior becomes material; or
- the owner considers accepting a maintained OpenClaw patch.
