# ADR 0001: Use OpenClaw as the agent host and one-assistant runtime

**Status:** Accepted; verification obligations narrowed by ADR 0040  
**Date:** July 21, 2026

## Context

The product needs Telegram conversation, model/provider access, persistent sessions, skills, scheduled work, queue steering, and MCP tool invocation. Building a custom Telegram bot and LLM loop would duplicate maintained host functionality and distract from fantasy-specific behavior.

The owner should perceive normal chat, scheduled work, and league events as one assistant rather than several workflow-specific bots or sessions.

## Decision

Use a pinned stable OpenClaw release as the maintained agent host, Telegram adapter, conversation/session runtime, model runtime, skills host, scheduler, and MCP client.

Use one primary main session for ordinary Telegram DMs, routine scheduled work, event notifications, and follow-up approvals. Use `steer` as the default queue behavior where the pinned release supports the verified semantics. Large background work may use an isolated session only when useful and must report to the main conversation.

Do not run Claude Code, Codex Cloud, or another ephemeral coding agent as the always-on product runtime. Do not build a custom agent loop or Telegram adapter.

## Consequences

- Fantasy-specific code remains focused on ESPN, calculations, and events.
- Session, Telegram, cron, MCP, auth, and backup behavior depend on OpenClaw and require pinned-version evidence/contract tests.
- The main session can receive competing user, event, and schedule inputs; writes therefore reload state immediately before submission.
- Model turns occur only when work arrives; no model process consumes continuously while idle.
- A future host replacement would require adapters around session/event/tool boundaries but should not change ESPN or fantasy-domain libraries.

## Alternatives rejected

- Custom Telegram bot and LLM orchestration loop.
- Separate visible session for each routine workflow.
- Always-on Claude Code or Codex Cloud instances.
- Ephemeral hosted runners as the product runtime.
