# OpenClaw Telegram delivery and interaction evidence

**Status:** Design-time evidence; revalidate against the pinned release
**Checked:** July 31, 2026
**Related:** ADR 0001, ADR 0006, ADR 0032, `OQ-OPENCLAW-01`, `OQ-OPENCLAW-02`,
`OQ-TELEGRAM-01`, `OQ-TELEGRAM-02`, `AS-OPENCLAW-01`, and `AS-OPENCLAW-03`

This record covers how the deployed assistant actually reaches Telegram, how a
turn can end without speaking, how events enter an active session, and which
interactive facilities exist. Several findings contradict assumptions the
design previously carried.

## 1. Transport

Long polling is the default Telegram transport. The polling watchdog restarts
after 120 seconds without a completed `getUpdates` liveness signal. Webhook
mode is opt-in through `channels.telegram.webhookUrl` and
`channels.telegram.webhookSecret`, with optional `webhookPath`, `webhookHost`,
`webhookPort`, and `webhookCertPath`.

Consequence: the deployment needs no inbound port, TLS certificate, or public
DNS name. Webhook configuration is deliberately absent.

## 2. Turn output and silence

Four mechanisms can prevent a turn from producing a Telegram message.

**`NO_REPLY` sentinel.** Case-insensitive; `no_reply` also matches. Configured
by `agents.defaults.silentReply` with `surfaces.<id>.silentReply` overrides.
Direct conversations never receive `NO_REPLY` prompt guidance, though a bare
silent token in a direct run is suppressed rather than delivered.

**`messages.visibleReplies`.** `"automatic"` (default) delivers turn text;
`"message_tool"` requires `message(action=send)` for visible output, making
silence the absence of a call.

**Cron `delivery.mode`.** `"announce"` fallback-delivers final text only if the
agent did not send; `"webhook"` POSTs the run payload; `"none"` performs no
automatic delivery. Under every mode the turn still runs and produces a
complete transcript, and the agent may use the `message` tool regardless —
explicitly including `none` and `--no-deliver`.

**`chat.send` `deliver`.** `deliver=true` requests outbound delivery;
`bestEffortDeliver=true` permits fallback to session-only execution. The
default therefore appears to be session-only, which must be confirmed.

`NO_REPLY` is not selected. [Issue #69470] reports suppression failing when the
model emits plain-text reasoning before the token, doubles the token with
punctuation, or uses a markdown reasoning preamble; only XML-style `<think>`
tags are stripped. It is closed as not planned, and the failure mode is raw
reasoning delivered to the owner's chat.

## 3. Queue modes and event injection

Documented queue modes are `steer`, `followup`, `collect`, and `interrupt`.
`chat.send` accepts a `queueMode` parameter that overrides the stored mode for
that request only, so each event injection may select its own.

Steering, when healthy, injects at **model boundaries** — after the assistant
requests tool calls, after the tool batch executes, and at turn end. It does
not interrupt an in-flight tool call and does not apply during model reasoning.

Steering is nevertheless unreliable in current releases:

- [Issue #48003] (open, created March 16, 2026, P1, labels including
  `message-loss` and `session-state`) reports that commit `9889c6da5`
  introduced `KeyedAsyncQueue` serialization, so messages wait for the previous
  turn to complete and reach the steering check after it has ended. The linked
  PR is from a fork and remains unmerged. No maintainer comment.
- [Issue #50880] reports steer silently degrading to followup behavior and was
  **closed as not planned** with no explanation.
- The 2026.3.22-beta.1 release notes describe steering documentation being
  updated "for the current upstream behavior."

The design therefore does not assume mid-turn steering. `interrupt` aborts the
active run and runs the newest message; `followup` waits for the turn to end;
`collect` coalesces within a debounce window.

Abort has its own defects: [#59536] (aborted and timeout runs can leak internal
partial assistant content to user-facing channels), [#62322] (unstable
next-turn state after aborted runs), and [PR #94412] (agent loop starting an
extra model turn after an aborted tool run). Aborted runs otherwise persist
buffered partial text into transcript history with abort metadata, though
[#48241] disputes whether that is correct behavior.

[Issue #23258] (open) reports that a Telegram-keyed session first created via
`chat.send` rather than an inbound Telegram message stores
`lastChannel: "webchat"`, routing replies to webchat where nothing is
listening. Workaround: establish the session with a real inbound message first.

## 4. Interactive facilities

**`ask_user`** accepts one to three questions, each with a snake_case `id`, a
`header` of at most 12 characters, a one-sentence `question`, and two to four
`options`, plus optional `multiSelect`. `timeoutSeconds` defaults to 900 and is
clamped to 30–3600. On Telegram it renders as native buttons for a single
question and degrades to numbered plain text otherwise; a free-text "Other" and
a Skip option are always present, and a plain-text reply works on any channel.
It is available only in the main session.

Critically, `ask_user` **pauses the agent turn**, and the session queue holds
incoming work behind an active turn. It is therefore unsuitable for
asynchronous approval and is not adopted.

**Message presentation** supports typed interactive blocks with `command`,
`callback`, `approval`, `question`, and `url`/`web-app` action types. Telegram
support is conditional on inline-button capability with text fallback.
Callback routing resolves through a channel plugin, so a `callback` button
requires plugin code; a `command` button dispatches through the native command
path and does not.

**Exec approvals** provide `deny`, `allowlist`, `ask`, `auto`, and `full`.
`auto` assembles a bounded review packet and has a **separate reviewer model**
decide, escalating ambiguous or high-risk cases to a human; the reviewer may
authorize only a single execution and must treat all inputs as untrusted. This
applies **exclusively to host exec commands**. There is no per-tool approval
gate for MCP tools.

The Telegram message tool supports `delete`, `edit`, `react`, `send`, and
`sticker`. There is no pin or unpin action; pinning exists only as a delivery
option, and [#30518] requesting pin/unpin actions is open.

## 5. Presentation and commands

Command names are normalized to `[a-z0-9_]{1,32}`; **hyphens are invalid**, and
[#18683] records `setMyCommands` failing on a native skill command name.
Per-skill frontmatter carries `user-invocable` (default true) and
`disable-model-invocation` (default false). `commands.nativeSkills` is auto-on
for Telegram. Telegram caps commands at 100 and OpenClaw does not enforce it
([#5787]).

Related defects: [#66682] (`commands.native` not registering `setMyCommands` at
startup) and [#15132] (built-in `/pair`, `/phone`, `/voice` registering despite
`commands.native=false`).

Streaming modes are `off`, `partial`, `block`, and `progress` (default).
`progress` keeps one editable status draft for tool progress and sends the
final answer separately. Tool visibility is controlled by
`streaming.progress.toolProgress` and `streaming.preview.toolProgress`.

`messages.ackReaction` and `messages.ackReactionScope` (`all`, `direct`,
`group-all`, `group-mentions`, `off`; default `group-mentions`) send an
acknowledgement emoji while processing. The reaction **persists** with no
documented removal, unlike Slack's `typingReaction` which is removed on
completion.

`typingMode` controls the Telegram typing indicator, implemented with a
`sendChatAction("typing")` keepalive refreshing every three seconds against a
five-second TTL. A large cluster of open issues reports it sticking
indefinitely until gateway restart — [#27493], [#27419], [#26621], [#27360],
[#26838], [#26174], [#27177], [#27450] — most commonly through orphaned
intervals after subagent spawn failure, which this product does not use.
[#26838] additionally reports persistence despite `typingMode: "never"`.

`errorPolicy` (`always`, `once`, `silent`) governs **channel-level
infrastructure error delivery** only. MCP tool errors return as tool results to
the model and are explained in natural language; product notifications such as
the ESPN authentication notice are agent-authored and unaffected.

Other presentation controls: `messages.responsePrefix` (default 🦞, or `auto`
from the agent name) and Telegram parse modes with HTML as the default.

## 6. Security

The advisory *OpenClaw < 2026.2.23 — ACP Permission Auto-Approval Bypass via
Untrusted Tool Metadata* records tool calls being auto-approved from untrusted
`toolCall.kind` metadata, bypassing interactive approval for read-class
operations. The pinned release must be 2026.2.23 or later.

Third-party OpenClaw security analyses circulate proposed defense frameworks
featuring tiered risk classification, 35 detection rules, and a semantic judge.
These are external proposals, not shipped functionality, and must not be
mistaken for platform behavior.

## 7. Product interpretation

- Long polling is the transport; no inbound network surface is required.
- Non-conversational turns default to non-delivery, and speech is an explicit
  `message` call. `NO_REPLY` is rejected as the mechanism.
- Event injections select `queueMode` per event from event priority rather than
  relying on `steer`.
- `ask_user` is not adopted anywhere, because a paused turn blocks the session.
- Approvals remain conversational agent judgment; no runtime gate exists for
  MCP tools, and the exec reviewer cannot apply to a deployment with no exec.
- Turn duration is the variable that makes queue serialization, steer
  limitations, and single-lane operation acceptable or costly.

## 8. Revalidation procedure

Against the pinned release:

1. Confirm long polling is active and no webhook configuration is present. Done
   as far as a bot-less check reaches, in
   `docs/research/openclaw-release-pin.md` §2; what remains is observing a
   `getUpdates` cycle against a live bot token.
2. Confirm `chat.send` without `deliver` runs a turn without delivering to
   Telegram, and that the `message` tool delivers from within such a turn.
3. Confirm cron `delivery.mode: "none"` suppresses fallback delivery while the
   turn still runs.
4. Test whether `steer` injects at model boundaries (#48003) and record the
   result; treat queued delivery as the supported fallback.
5. Test `interrupt` for partial-output leakage (#59536) and next-turn state
   stability (#62322).
6. Establish the main session from an inbound Telegram message before starting
   Fantasy Events (#23258).
7. Confirm the command menu registers (#66682) and that unwanted built-in
   commands can be suppressed (#15132).
8. Determine what `streaming.progress.toolProgress: false` actually renders.
9. Observe typing-indicator behavior on `chat.send`-triggered turns and check
   for stuck indicators.
10. Verify the `message` tool's targeting scope and whether it can be confined
    to the current conversation.

## Evidence

- [Gateway protocol](https://docs.openclaw.ai/gateway/protocol)
- [Command queue](https://docs.openclaw.ai/concepts/queue)
- [Queue steering](https://docs.openclaw.ai/concepts/queue-steering)
- [Messages](https://docs.openclaw.ai/concepts/messages)
- [Telegram channel](https://docs.openclaw.ai/channels/telegram)
- [Channel configuration](https://docs.openclaw.ai/gateway/config-channels)
- [Agent configuration](https://docs.openclaw.ai/gateway/config-agents)
- [Tool configuration](https://docs.openclaw.ai/gateway/config-tools)
- [Skills](https://docs.openclaw.ai/tools/skills)
- [Slash commands](https://docs.openclaw.ai/tools/slash-commands)
- [ask_user](https://docs.openclaw.ai/tools/ask-user)
- [Message presentation](https://docs.openclaw.ai/plugins/message-presentation)
- [Exec approvals](https://docs.openclaw.ai/tools/exec-approvals)
- [Exec approvals advanced](https://docs.openclaw.ai/tools/exec-approvals-advanced)
- [Auto mode announcement](https://openclaw.ai/blog/safer-than-yolo-auto-mode-for-exec-approvals)
- [Cron jobs](https://docs.openclaw.ai/automation/cron-jobs)
- [Telegram Bot API](https://core.telegram.org/bots/api)
- [VulnCheck advisory](https://www.vulncheck.com/advisories/openclaw-acp-permission-auto-approval-bypass-via-untrusted-tool-metadata)

[Issue #48003]: https://github.com/openclaw/openclaw/issues/48003
[Issue #50880]: https://github.com/openclaw/openclaw/issues/50880
[Issue #69470]: https://github.com/openclaw/openclaw/issues/69470
[Issue #23258]: https://github.com/openclaw/openclaw/issues/23258
[#59536]: https://github.com/openclaw/openclaw/issues/59536
[#62322]: https://github.com/openclaw/openclaw/issues/62322
[#48241]: https://github.com/openclaw/openclaw/issues/48241
[PR #94412]: https://github.com/openclaw/openclaw/pull/94412
[#30518]: https://github.com/openclaw/openclaw/issues/30518
[#18683]: https://github.com/openclaw/openclaw/issues/18683
[#66682]: https://github.com/openclaw/openclaw/issues/66682
[#15132]: https://github.com/openclaw/openclaw/issues/15132
[#5787]: https://github.com/openclaw/openclaw/issues/5787
[#27493]: https://github.com/openclaw/openclaw/issues/27493
[#27419]: https://github.com/openclaw/openclaw/issues/27419
[#26621]: https://github.com/openclaw/openclaw/issues/26621
[#27360]: https://github.com/openclaw/openclaw/issues/27360
[#26838]: https://github.com/openclaw/openclaw/issues/26838
[#26174]: https://github.com/openclaw/openclaw/issues/26174
[#27177]: https://github.com/openclaw/openclaw/issues/27177
[#27450]: https://github.com/openclaw/openclaw/issues/27450
