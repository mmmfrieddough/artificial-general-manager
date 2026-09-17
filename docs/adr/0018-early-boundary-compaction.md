# ADR 0018: Compact at completed-turn boundaries with generous task headroom

**Status:** Accepted; compaction mode and its threshold amended by ADR 0055;
the reserve overtaken by the release and settled by ADR 0072; verification
obligations narrowed by ADR 0040; memory flush disabled by ADR 0049  
**Date:** July 26, 2026

## Context

Most conversation history is useful only while completing the task at hand.
After a task finishes, correctness-relevant state should already live in an
authoritative system: current source state, structured memory, pending workflow
state, the scheduler, event SQLite, an audit log, or reviewed repository
documentation. A generated compaction summary is useful continuity insurance,
but it should not become an operational database.

The important failure mode is starting a substantial new task when the active
context is already nearly full. Reactive compaction during that task can lose
useful working detail even when the summary is reasonable.

Embedded OpenClaw already performs threshold compaction after a successful
turn and serializes compaction with other work in the same session lane.
Current defaults preserve a recent transcript tail, recent user/assistant
turns, tool-call/result pairing, and opaque identifiers. Those defaults are
close to the product's needs. The default effective reserve of approximately
20,000 tokens is intended mainly as overflow/output housekeeping, however, and
is small relative to the commonly advertised 272,000-token active budget of
the selected GPT subscription route.

## Decision

Use OpenClaw's built-in `safeguard` compaction and default summarization
behavior. Treat a compaction summary as low-authority conversational
continuity, not as authoritative state.

Configure threshold compaction to retain generous room for the next task at a
completed-turn boundary. The initial target is:

```json5
{
  agents: {
    defaults: {
      compaction: {
        mode: "safeguard",
        reserveTokens: 50000
      }
    }
  }
}
```

The pinned-release contract test must prove that this field actually produces
the intended threshold. If model discovery or OpenClaw semantics differ, use
the smallest equivalent configuration that triggers compaction at roughly
80–85% of the active context window.

Keep the pinned release's defaults where they remain close enough:

- approximately 20,000 recent transcript tokens retained verbatim;
- three recent user/assistant turns retained in safeguard mode;
- strict opaque-identifier preservation and safeguard quality checks;
- the normal primary model and reasoning setting for compaction;
- pre-compaction memory flush, since disabled by ADR 0049, enabled with the selective `MEMORY.md`-only
  prompt defined by ADR 0019; and
- mid-turn pressure precheck disabled initially.

Do not add an agent-selected `/compact` policy, background compaction job,
custom summary prompt, custom compaction model, or custom context engine
initially. Incoming work may wait behind serialized compaction; it must not be
merged into the compaction turn.

No correctness-critical or authorization-relevant fact may exist only in old
conversation history, a compaction summary, or freeform memory. In particular,
current fantasy state, pending actions, exact approval scope, scheduler state,
event checkpoints, and write outcomes retain their existing authoritative
homes. A recent exact proposal awaiting approval must remain in the verbatim
tail or explicit pending workflow state.

Freeform memory remains useful for low-stakes, owner-directed customization and
tentative recollection that does not justify a structured field—for example,
an informal request to watch for a type of opportunity. ADR 0019 confines it
to one small curated `MEMORY.md`; dated notes, reset-time transcript capture,
and dreaming are disabled. The usage-triggered flush, before ADR 0049 disabled
it, reads and minimally
updates only that file when a note qualifies and otherwise remains silent. It
cannot override current direction, structured memory, repository policy, or
authoritative current state.

The design-time evidence is recorded in
`docs/archive/openclaw-context-window-and-compaction.md` and must be
revalidated against the pinned release.

## Consequences

- Compaction may occur more often than the OpenClaw default, but normally after
  completed turns rather than from opportunistic agent judgment.
- Immediate conversational continuity is supplied primarily by the retained
  verbatim tail; the summary carries only older background.
- A representative task for each released workflow must complete without
  planned compaction. Large deterministic search spaces remain bounded outside
  the model.
- The post-compaction fixed-context baseline determines actual frequency. If
  it is too near the chosen threshold, context must be reduced or the
  provider/runtime decision reconsidered rather than repeatedly compacting.
- Compaction consumes model quota and can delay queued messages. Duration,
  failures, frequency, pre/post token counts, and queued-message behavior must
  be observable.
- The selected GPT model has a native context larger than the route currently
  advertises. Expensive API long-context opt-in is not the initial workaround.

## Reconsideration triggers

Revisit this decision when:

- the pinned GPT subscription route advertises a materially different active
  context budget;
- measured fixed context exceeds roughly half of the active budget;
- a representative released workflow cannot finish with comfortable headroom;
- compaction happens after nearly every ordinary exchange;
- compaction latency, quota consumption, failure, or session blocking becomes
  material;
- selective memory flushes frequently consume quota without producing a useful
  update;
- tool-result growth justifies enabling the mid-turn precheck or pruning; or
- a different provider/runtime offers a materially better total fit.

## Alternatives rejected

- Relying on the approximately 20,000-token default reserve without
  measurement. It may begin a new task too close to the active limit.
- Compacting after every task regardless of context use. This wastes quota and
  interrupts natural conversation.
- Letting the agent decide when to issue `/compact`. Threshold maintenance is
  simpler and less variable.
- Treating compaction summaries as durable workflow state.
- Disabling freeform memory merely because compaction summaries have little
  durable value; the two mechanisms serve different purposes.
- Using the default dated-note flush prompt or accumulating a daily journal.
