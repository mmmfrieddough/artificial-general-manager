# OpenClaw context-window and compaction evidence

**Status:** Design-time evidence; revalidate against the pinned release  
**Checked:** July 26, 2026  
**Related:** ADR 0017, ADR 0018, `OQ-CONTEXT-04`, `OQ-CONTEXT-06`, and
`AS-OPENCLAW-04`

## 1. Model capacity versus active runtime budget

OpenAI documents GPT-5.6 Sol with a 1,050,000-token model context window and a
128,000-token maximum output. This is native provider capacity, not proof that
every subscription or runtime route exposes the whole window.

OpenClaw documents a separate active `contextTokens` budget. Its ChatGPT/Codex
OAuth catalog commonly advertises 272,000 active tokens for GPT-5.6. Direct
API-key GPT-5.6 also defaults to 272,000 in OpenClaw. A deliberately configured
direct-API route can use approximately 922,000 input tokens after reserving the
maximum output allowance, but OpenAI applies higher long-context pricing above
272,000 input tokens.

Anthropic and OpenClaw document a 1,000,000-token context window for Claude
Opus 5 when the credential has long-context access.

Evidence:

- [OpenAI GPT-5.6 Sol model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol)
- [OpenClaw OpenAI context defaults](https://docs.openclaw.ai/providers/openai#context-window-defaults-and-long-context-opt-in)
- [Anthropic context-window documentation](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [OpenClaw Anthropic provider documentation](https://docs.openclaw.ai/providers/anthropic#1m-context-window)

Consequence: the initial GPT subscription deployment must be planned and tested
as approximately 272,000 active tokens unless live catalog evidence proves
otherwise. Native model specifications must not be substituted for the
effective route budget.

## 2. OpenClaw compaction lifecycle

For the embedded runtime, OpenClaw performs automatic compaction after a
successful turn when current context exceeds the active window minus reserved
headroom. It also performs overflow-recovery compaction. Manual compaction
rejects same-turn steering; incoming work waits for the session lane.

Compaction persists a summary into the transcript and keeps a recent tail. The
current documentation identifies:

- automatic compaction enabled;
- `safeguard` as the new-configuration mode;
- a base reserve of 16,384 tokens with an embedded safety floor commonly
  documented as 20,000;
- 20,000 recent transcript tokens retained by default;
- three recent user/assistant turns retained by safeguard mode;
- strict identifier preservation;
- pre-compaction memory flush enabled; and
- mid-turn pressure precheck disabled.

OpenClaw documentation and implementation have changed in this area, and
historical releases have had threshold, timeout, and session-lane issues.
Configuration values therefore require pinned-version behavior tests rather
than schema-only validation.

Evidence:

- [OpenClaw compaction concept](https://github.com/openclaw/openclaw/blob/main/docs/concepts/compaction.md)
- [OpenClaw session-management and compaction reference](https://github.com/openclaw/openclaw/blob/main/docs/reference/session-management-compaction.md)
- [OpenClaw agent configuration reference](https://docs.openclaw.ai/gateway/config-agents#agentsdefaultscompaction)
- [OpenClaw steering behavior](https://docs.openclaw.ai/concepts/queue-steering)

## 3. Product interpretation

- Old conversation and generated summaries are continuity aids.
- The retained recent tail protects immediate follow-ups and exact pending
  proposals.
- Important durable facts have an explicit authoritative home outside the
  compaction summary.
- The product should compact early enough to leave room for a fresh task, but
  not after every exchange.
- The provisional 50,000-token reserve corresponds to a trigger near 82% of a
  272,000-token active budget.
- Actual post-compaction baseline and representative task growth determine
  whether that target is appropriate.

## 4. Revalidation procedure

Against the pinned release and live selected route:

1. Record model `contextWindow` and effective `contextTokens`.
2. Measure fixed prompt, compaction summary, retained tail, and tool schemas.
3. Confirm the configured reserve changes the after-turn trigger.
4. Confirm the recent token tail and recent turns remain verbatim.
5. Confirm current-reference and stable system material do not enter the
   summary.
6. Send a new message during compaction and confirm it queues safely.
7. Exercise timeout/failure recovery without manual transcript surgery.
8. Run representative lineup and later large-workflow tasks from a
   post-compaction baseline.
