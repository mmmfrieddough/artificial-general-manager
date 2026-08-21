# OpenClaw agent-facing scheduler

**Status:** Observation against the pinned release
**Checked:** August 19, 2026
**Related:** `FR-SCHED-005`, `FR-SCHED-009`, `FR-SCHED-010`, `FR-SCHED-011`,
`FR-SCHED-013`, `NFR-SEC-013`, ADR 0015, ADR 0016, ADR 0020, ADR 0029,
ADR 0037, `OQ-SCHED-02`

What the pinned release puts in front of the model when scheduling is enabled,
which turns receive it, what it accepts, and which setting decides it.
Everything here was observed on the date above against OpenClaw 2026.7.1
(`2d2ddc4`) from the `nix develop .#openclaw` shell.

`docs/research/openclaw-capability-catalog-and-mcp.md` §12 named this gap
explicitly: "absence of the `cron` tool from the catalog says nothing about the
scheduler." This record closes it and is otherwise the same method.

## 1. How this was observed

A throwaway configuration was pointed at through `OPENCLAW_CONFIG_PATH`, with
state under `OPENCLAW_STATE_DIR` and a loopback Gateway under token auth. The
tool policy was the deployed one plus `cron` in `tools.alsoAllow` and without
`group:automation` in `tools.deny`, so that nothing in this project's own
configuration could account for the tool being absent.

Three instruments:

- **A stub OpenAI-compatible provider** registered through `models.providers`,
  recording every request body. The `tools` array of that body is the effective
  model-visible catalog by construction. The stub also replays a scripted `cron`
  call as the first assistant message and records the tool result the runtime
  sends back, which is how each result below was driven from inside a real agent
  turn rather than from an operator connection.
- **A WebSocket client that chooses its own scope set** on connect. This matters:
  the CLI requests least-privilege scopes per method, so it cannot reach the
  owner-gated branch at all, and an early version of this record drew a much
  broader conclusion from that artifact of its own instrument.
- **The Gateway's own RPC surface** for operator-side comparisons and for
  forcing a job to run.

Every claim carries an evidence state in the `docs/research/README.md`
vocabulary. Section 10 says what this does not cover.

## 2. Cron is an owner-gated control-plane tool

**Observed.** The release classes `cron` with `gateway` and `nodes` as a core
tool requiring sender owner identity, and removes it whenever the turn's owner
flag is explicitly false. The removal names itself in the audit log:

```text
[agents/tool-policy] tool policy removed 1 tool(s) via gateway sender owner-only
tools.deny: cron; matched cron
```

**Observed in the release's code.** Three independent things set that flag true:
an identity match against the configured owner list, an internal-channel caller
holding the `operator.admin` Gateway scope, and a wildcard entry in
`commands.ownerAllowFrom`, which short-circuits the check for every sender.

## 3. Which turns receive the tool

**Observed**, each row a separate run against the same configuration except
where the row names the difference:

| Turn | `cron` present | Can it create a job |
|---|---|---|
| `openclaw agent` from the CLI | no | n/a |
| Gateway `chat.send` from a least-privilege client | no | n/a |
| Gateway `chat.send` from an `operator.admin` client | yes | **yes** |
| main-session cron job waking the agent, no owner wildcard | no | n/a |
| main-session cron job waking the agent, `ownerAllowFrom: ["*"]` | yes | **yes** |
| isolated cron job running an `agentTurn` | yes | no, see section 4 |

The two main-session rows are one job forced twice with only
`commands.ownerAllowFrom` changed between runs, so the difference is that
setting and not the job, the session, or the schedule.

**Observed.** A job created from the cron-woken turn carries
`owner.sessionKey` of the form `agent:main:cron:<jobId>:run:<runId>`, so the
release records that the job was born inside a cron run.

**Observed.** A **specific** owner entry does not reach this path. With
`commands.ownerAllowFrom` naming a concrete identity, and the tick bound to a
main session whose stored delivery context carried that identity as its
recipient, the woken turn still had no `cron`. Only the wildcard satisfied it.
The control for that negative is the row above: the same job, same session, same
delivery context, wildcard substituted, produced the tool and a created job.

**Untested.** That negative used an injected `webchat` delivery context rather
than a real Telegram message, which carries provider and account metadata this
did not. A real owner direct message may present sender candidates that match a
specific entry. What is established is that binding a job to a session whose
context names the owner is not on its own enough.

## 4. A cron-triggered isolated run may only clean up after itself

**Observed.** An agent turn started by an **isolated** cron job carries a
self-cleanup grant scoped to that job's id. Driven from inside such a run, one
scenario per forced run:

| Call | Result |
|---|---|
| `add` a one-shot job | `Cron tool is restricted to the current cron job.` |
| `update` its own job | `Cron tool is restricted to the current cron job.` |
| `run` its own job with `runMode: "force"` | `Cron tool is restricted to the current cron job.` |
| `remove` a different job's id | `Cron tool is restricted to the current cron job.` |
| `wake` | `Cron tool is restricted to the current cron job.` |
| `list` | succeeded, containing only its own job, while the store held two |
| `status` | succeeded, reduced to `{"enabled": true}` |
| `get` its own job id | succeeded, returning the whole job |
| `remove` its own job id | `{"ok": true, "removed": true}` |

All nine actions of section 6 are covered. `update` and `run` were driven
against the run's **own** job id, so the refusal is the action being outside the
grant rather than the target being outside it. The operator connection asked the
same `status` question at the same moment and received `enabled`, `jobs`,
`nextWakeAtMs`, `storage`, `storePath`, and `sqlitePath`.

**Observed in the release's code.** The grant is attached whenever the turn's
trigger is cron and a job id is present, with no configuration key beside it.

**Derived.** The main-session path escapes it because that job enqueues a system
event and wakes the heartbeat rather than running a dedicated cron agent turn,
so the turn carries no job id to scope against. This is why the two cron rows in
section 3 differ in kind and not only in the owner flag.

## 5. A main-session job runs on the heartbeat

**Observed.** A `sessionTarget: "main"` job does not run the agent itself. It
enqueues its system event and asks the heartbeat to run, immediately for
`wakeMode: "now"` and otherwise at the next poll. One job was forced twice with
only `agents.defaults.heartbeat.every` changed between runs:

| `heartbeat.every` | Recorded run | Turn produced |
|---|---|---|
| `0m` | `status: "skipped"`, `error: "disabled"` | none |
| `5m` | `status: "ok"` | yes |

**Observed.** The turn it produces is an ordinary heartbeat poll on the main
session, and under the owner wildcard it carries the same unrestricted scheduler
as any other main-session turn. A job was created from inside one.

**Observed in the release's documentation.** The heartbeat interval is
`agents.defaults.heartbeat.every`, `0m` disables it, its prompt is configurable
and by default instructs the agent to read a workspace checklist file, and
skipped runs do not raise failure alerts unless `failureAlert.includeSkipped` is
set. It takes an interval and an optional active-hours window; there is no cron
expression for it.

**Derived**, on August 21, 2026 against the same release, from the heartbeat
preflight rather than from a run. A
poll that reads its checklist file and finds nothing in it returns
`skipReason: "empty-heartbeat-file"` and dispatches no model call at all. Empty
there means the file exists and every line of it is blank, an HTML comment, a
Markdown heading, a fence marker, or a bare list stub such as `- ` or `- [ ]`;
the check strips comments first and a declared periodic task or a due commitment
overrides it. A missing file does not qualify and the poll runs. So a checklist
seeded with a heading and an empty list, which is the natural placeholder shape,
stops the declared tick while `heartbeat.every` still reads as configured, and
the skipped run raises no alert by the finding above. A wake reached through a
cron enqueue or a wake payload bypasses the gate, so the deployment's own
six-hourly poll is the path this reaches. **Untested:** no poll was run against
such a file.

The same preflight is why the file's prose is not decoration: everything in it
outside a `tasks:` block is appended to the heartbeat prompt on every path that
dispatches a turn.

**Unresolved.** The `systemEvent` text did not reach the woken turn in this
environment. The turn's user message was the bare heartbeat poll. That held for
a job with no session binding, for one bound to the main session, and for an
event enqueued directly through the CLI, bypassing cron entirely. Because the
direct path fails identically, this is more likely an artifact of a probe
workspace carrying no checklist file, with bootstrap and startup context
disabled, than a property of the mechanism, and the release's own documentation
describes these events as self-contained reminders. Recorded as open rather than
as either finding.

## 6. The effective schema

**Observed**, from the `cron` entry of the provider request. Nine actions,
`action` the only required property:

```text
status, list, get, add, update, remove, run, runs, wake
```

Top-level properties beside `action`: `gatewayUrl`, `gatewayToken`, `timeoutMs`,
`includeDisabled`, `job`, `jobId`, `id`, `patch`, `text`, `mode`, `runMode`,
`contextMessages`, `agentId`, `sessionKey`.

`job` carries `name`, `declarationKey`, `displayName`, `owner`, `schedule`,
`trigger`, `sessionTarget`, `wakeMode`, `payload`, `delivery`, `agentId`,
`description`, `enabled`, `deleteAfterRun`, `sessionKey`, `failureAlert`. The
`job`, `schedule`, `payload`, and `delivery` objects each set
`additionalProperties: true`.

`schedule.kind` offers `at`, `every`, and `cron`. `payload` carries `kind`
(`systemEvent` or `agentTurn`), `text`, `message`, `model`, `thinking`,
`fallbacks`, `toolsAllow`, `timeoutSeconds`, `lightContext`, and
`allowUnsafeExternalContent`. `delivery` carries `mode` (`none`, `announce`,
`webhook`), `channel`, `to`, `threadId`, `accountId`, `bestEffort`, and
`failureDestination`.

## 7. What the surface excludes on its own

**Observed in the pinned release's code**, in the agent tool rather than in the
Gateway beneath it:

- **Host commands.** A `payload.kind` of `command` is refused with "cron command
  payloads cannot be created or edited through the agent cron tool; use the CLI
  or Gateway API." The shipped documentation says the same from the other side:
  command cron requires `operator.admin`.
- **Watched-process schedules.** A `schedule.kind` of `on-exit` is refused by
  the same guard, which is why that kind appears in the CLI and not in the tool
  schema of section 6.
- **Cross-agent targets.** `job.agentId` must match the calling agent and is
  then overwritten with it; `sessionKey` and a `session:<id>` `sessionTarget`
  must resolve to the calling agent; `patch.agentId` cannot be changed at all.
- **Tool escalation.** A job's `payload.toolsAllow` is intersected with the
  creating turn's own effective allowlist. A job created from the deployed
  surface came back carrying exactly that surface.
- **Arbitrary Gateway targets.** `gatewayUrl` is accepted only for loopback on
  the configured port or for an already-configured remote, and rejects
  credentials, paths, queries, and non-websocket protocols.

**Observed.** Trigger scripts, which the release documents as unattended code
execution under the creating agent's full tool policy, are refused unless
`cron.triggers.enabled` is explicitly true: "cron triggers are disabled; set
cron.triggers.enabled=true." The evaluator is constructed only under the same
explicit true.

## 8. What remains exposed

**Observed.** Two authority classes survive in the schema of section 6:

- **Arbitrary webhook delivery.** `delivery.mode: "webhook"` takes any `http(s)`
  URL in `delivery.to`, and `delivery.failureDestination` carries the same
  field. The tool's own validation is that the string parses as an HTTP or HTTPS
  URL and nothing else. What the release then does with it is its documented
  behavior rather than something seen here: a POST of the finished run event,
  carrying `cron.webhookToken` as a bearer token when one is set.
- **Per-job model and runtime overrides.** `payload.model`, `fallbacks`,
  `thinking`, `timeoutSeconds`, `lightContext`, and `allowUnsafeExternalContent`
  are all writable per job.

**Derived.** Neither can be removed by configuration. The cron settings the
release documents are `enabled`, `store`, `maxConcurrentRuns`, `triggers.*`,
`retry.*`, `webhook`, `webhookToken`, `sessionRetention`, and `runLog.*`, and
none of them constrains a delivery target or a per-job override. That list is
the union of the release's configuration reference and its own settings help,
which disagree: `cron.triggers` appears in the first and not the second, so
neither is treated here as exhaustive.

**Derived.** There is no per-tool policy for the scheduler. The messaging tool
takes an action allowlist and the shell and web tools take settings of their
own; the cron tool reads none, so it is admitted or denied whole.

## 9. Ownership, and what the agent can reach

**Observed.** `declarationKey` is a create-or-converge identity. Two `cron.add`
calls carrying the same key and different schedules left one job, whose schedule
was the second value; the first reported `created: true` and the second
`created: false, updated: true`, and a list afterwards held one row rather than
two. **Observed in the release's code:** a key matching more than one job in
scope raises rather than choosing one.

**Observed.** Caller scope is the **agent**, not the creating session or client.
From an owner-flagged turn the agent listed every job belonging to its agent id,
including one an operator had created through the CLI, and then removed that
job. Nothing distinguished the operator's job from its own.

**Inferred.** A job owned by a different agent id would fall outside that scope
and be unreachable. The guard compares owning agent ids, and nothing here
exercised a second agent.

## 10. What this does not establish

- **A real Telegram owner turn**, per section 3. Both the positive expectation
  for a direct message and the negative for a specific allowlist entry rest on
  substituted delivery contexts.
- **Firing behavior.** Every job here was forced. Nothing waited for a schedule,
  so stagger, retry, backoff, and overdue-at-startup handling are untouched.
- **Delivery.** No webhook was ever posted and no channel was connected. The
  webhook exposure in section 8 is the accepted field and the absent constraint,
  not an observed outbound request.
- **A second agent id**, which section 9 marks inferred.
- **Longevity.** Every observation is single-turn against a fresh store.

## 11. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` at a scratch
configuration carrying `cron` in `tools.alsoAllow`, `OPENCLAW_STATE_DIR` at a
scratch directory, and a recording stub registered through `models.providers`.

```console
$ openclaw gateway run --port <port> --auth token --token <token>
$ openclaw cron add --name tick --every 6h --session main \
    --system-event "reconcile the schedule" --wake now --json
$ openclaw gateway call cron.run --url ws://127.0.0.1:<port> --token <token> \
    --params '{"id":"<job-id>","mode":"force"}'
```

The provider request captured by that forced run holds the schema of section 6
when the owner wildcard is set, and does not when it is not. Scripting the stub
to answer with a `cron` tool call, one call per forced run, produces the results
of section 4; the tool result arrives in the messages of the following request.

Reaching the `operator.admin` rows needs a client that asks for that scope on
connect, which the CLI does not do. A short WebSocket client suffices: protocol
4, a client id the release recognizes, `role: "operator"`, and the shared token.
No device pairing was required.

Set `gateway.auth.mode` to `token`, as
`docs/research/openclaw-capability-catalog-and-mcp.md` §13 already records:
under `none` the CLI falls back to the embedded runtime without saying so, and
the embedded runtime registers no `cron` tool at all, which reads exactly like
the owner gate and is not it.
