# OpenClaw agent-facing scheduler

**Status:** Observation against the pinned release
**Checked:** August 19, 2026
**Related:** `FR-SCHED-005`, `FR-SCHED-009`, `FR-SCHED-010`, `FR-SCHED-011`,
`FR-SCHED-013`, `NFR-SEC-013`, ADR 0015, ADR 0016, ADR 0020, ADR 0029,
ADR 0037, `OQ-SCHED-02`

What the pinned release puts in front of the model when scheduling is enabled,
which turns receive it, and what it will and will not accept. Everything here
was observed on the date above against OpenClaw 2026.7.1 (`2d2ddc4`) from the
`nix develop .#openclaw` shell.

`docs/research/openclaw-capability-catalog-and-mcp.md` §12 named this gap
explicitly: "absence of the `cron` tool from the catalog says nothing about the
scheduler." This record closes it and is otherwise the same method.

## 1. How this was observed

A throwaway configuration was pointed at through `OPENCLAW_CONFIG_PATH`, with
state under `OPENCLAW_STATE_DIR` and a loopback Gateway on port 18921 under
token auth. The tool policy was the deployed one plus `cron` in
`tools.alsoAllow` and without `group:automation` in `tools.deny`, so that
nothing in this project's own configuration could account for the tool being
absent.

Two instruments:

- **A stub OpenAI-compatible provider** registered through `models.providers`,
  recording every request body it received. The `tools` array of that body is
  the effective model-visible catalog by construction, and its `cron` entry is
  the effective schema. The stub also replays a scripted `cron` tool call as
  the first assistant message of a run and records the tool result the runtime
  sends back, which is how each negative below was driven from inside a real
  agent turn rather than from an operator connection.
- **The Gateway's own RPC surface** through `openclaw gateway call`, for the
  operator-side comparisons and for forcing a job to run.

Every claim carries an evidence state in the `docs/research/README.md`
vocabulary. Section 8 says what this does not cover.

## 2. Cron is an owner-gated control-plane tool

**Observed.** The release classes `cron` with `gateway` and `nodes` as a core
tool requiring sender owner identity on Gateway-scoped surfaces. When the turn's
sender is not the owner it is removed by a policy step of its own, which names
itself in the audit log:

```text
[agents/tool-policy] tool policy removed 1 tool(s) via gateway sender owner-only
tools.deny: cron; matched cron
```

That line appeared on three separate turn kinds, each of which received the
other four tools of the configured surface and not `cron`:

| Turn | `cron` in the provider request |
|---|---|
| `openclaw agent` from the CLI | absent |
| main-session cron job firing a `systemEvent` and waking the heartbeat | absent |
| Gateway `chat.send` from a client without `operator.admin` | absent |
| isolated cron job running an `agentTurn` | **present** |

The last row is the control: the same configuration puts `cron` in front of the
model there, so the removals above are the owner gate rather than registration,
the `minimal` profile, or the project's deny list. Had the gate not been the
cause, the tool would have been missing from that run too.

**Derived.** The gate denies on an explicit non-owner sender rather than on an
unset one, which is why the cron-triggered run keeps the tool: nothing on that
path sets the flag either way.

**Untested.** A turn from the owner's own Telegram direct message. Ownership
there is decided by matching the sender against configured owner identity rather
than by Gateway scopes, so that turn is expected to keep `cron` and to keep it
unrestricted. Nothing in this exercise drove Telegram, and no attempt to reach
the owner branch through the internal chat channel succeeded, because that path
wants an `operator.admin` connection this harness could not obtain.

## 3. A cron-triggered run may only clean up after itself

**Observed.** Every agent turn started by a cron job carries a narrow
self-cleanup grant scoped to that job's id. Driven from inside such a run, with
one scenario per forced run:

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

Every one of the nine actions in section 4 is covered. `update` and `run` were
driven against the run's **own** job id, so the refusal is the action being
outside the grant rather than the target being outside it.

The operator connection asked the same `status` question at the same moment and
received `enabled`, `jobs`, `nextWakeAtMs`, `storage`, `storePath`, and
`sqlitePath`, so the reduction above is the grant and not the release having
little to say.

**Derived.** Sections 2 and 3 together leave no observed turn in which the
deployed agent can create a scheduled job. The turn kinds that would run
derivation lose the tool to the owner gate, and the one turn kind that keeps it
may only remove itself. Granting the untested owner branch of section 2 does not
change this: it would put creation inside owner-initiated conversation, which is
not a schedule.

## 4. The effective schema

**Observed**, from the `cron` entry of the provider request in the isolated
run. Nine actions, `action` the only required property:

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
`additionalProperties: true`, so the shape is open at every level that matters.

`schedule.kind` offers `at`, `every`, and `cron`. `payload` carries `kind`
(`systemEvent` or `agentTurn`), `text`, `message`, `model`, `thinking`,
`fallbacks`, `toolsAllow`, `timeoutSeconds`, `lightContext`, and
`allowUnsafeExternalContent`. `delivery` carries `mode` (`none`, `announce`,
`webhook`), `channel`, `to`, `threadId`, `accountId`, `bestEffort`, and
`failureDestination`.

## 5. What the surface excludes on its own

**Observed** in the pinned release's own code, in the agent tool rather than in
the Gateway beneath it:

- **Host commands.** A `payload.kind` of `command` is refused with "cron command
  payloads cannot be created or edited through the agent cron tool; use the CLI
  or Gateway API." The shipped documentation says the same from the other side:
  command cron is an operator-admin automation surface, and creating one
  requires `operator.admin`.
- **Watched-process schedules.** A `schedule.kind` of `on-exit` is refused by
  the same guard, which is why that kind appears in the CLI and not in the tool
  schema of section 4.
- **Cross-agent targets.** `job.agentId` must match the calling agent and is
  then overwritten with it; `sessionKey` and a `session:<id>` `sessionTarget`
  must resolve to the calling agent; `patch.agentId` cannot be changed at all;
  the `list` filter and the `wake` target are held to the same agent.
- **Tool escalation.** A job's `payload.toolsAllow` is intersected with the
  creating turn's own effective allowlist, so a job cannot be given a tool its
  creator does not hold.
- **Arbitrary Gateway targets.** `gatewayUrl` is accepted only for loopback on
  the configured port or for an already-configured remote Gateway, and rejects
  credentials, paths, queries, and non-websocket protocols.

**Observed.** Trigger scripts, which the release documents as unattended code
execution under the creating agent's full tool policy, are refused unless
`cron.triggers.enabled` is explicitly true: "cron triggers are disabled; set
cron.triggers.enabled=true." The evaluator is constructed only under the same
explicit true.

## 6. What remains exposed

**Observed.** Two of the authority classes `FR-SCHED-011` names survive in the
schema of section 4:

- **Arbitrary webhook delivery.** `delivery.mode: "webhook"` takes any `http(s)`
  URL in `delivery.to`, and `delivery.failureDestination` carries the same
  field. The tool's own validation is that the string parses as an HTTP or
  HTTPS URL and nothing else. What the release then does with it is its
  documented behavior rather than something seen here: a POST of the finished
  run event, carrying `cron.webhookToken` as a bearer token when one is set.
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

**Observed.** Caller scope is the agent, not the creating session. Where the
tool is unrestricted, every job sharing the agent's agent id is readable,
editable, runnable, and removable by it, whoever created it. A job written by an
operator for that same agent is not distinguishable to the guard.

## 7. Ownership primitives the release does provide

**Observed.** `declarationKey` is a create-or-converge identity. Two `cron.add`
calls carrying the same key and different schedules left one job, whose schedule
was the second value; the first reported `created: true` and the second
`created: false, updated: true`, and a list afterwards held one row rather than
two. **Observed in the release's code:** a key matching more than one job in
scope raises rather than choosing one.

**Observed.** A job carries an `owner` object of `agentId` and `sessionKey`
alongside its own `agentId`, and declaration matching is scoped by it.

**Inferred.** Those two together are enough for the idempotent reconciliation
`FR-SCHED-005` asks for, provided the caller is the one holding the identity
scheme. Nothing in the release derives ownership from the key itself.

## 8. What this does not establish

- **The owner's Telegram branch**, per section 2. It is the one path on which
  the unrestricted tool was never seen.
- **Whether an owner-created job is reachable from a differently-owned agent
  id.** Making the reconciliation tick immune to a deployed agent that does hold
  the native tool would rest on that, and it was not tested, because the decision
  this record supports does not put the tool in front of the agent at all.
- **Firing behavior.** Every job here was forced. Nothing waited for a schedule,
  so stagger, retry, backoff, and overdue-at-startup handling are untouched.
- **Delivery.** No webhook was ever posted and no channel was connected. The
  webhook exposure in section 6 is the accepted field and the absent constraint,
  not an observed outbound request.
- **Longevity.** Every observation is single-turn against a fresh store.

## 9. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` at a scratch
configuration carrying `cron` in `tools.alsoAllow`, `OPENCLAW_STATE_DIR` at a
scratch directory, and a recording stub registered through `models.providers`.

```console
$ openclaw gateway run --port 18921 --auth token --token <token>
$ openclaw cron add --name probe --every 1h --session isolated \
    --message "probe run" --no-deliver --json
$ openclaw gateway call cron.run --url ws://127.0.0.1:18921 --token <token> \
    --params '{"id":"<job-id>","mode":"force"}'
```

The provider request captured by that forced run holds the schema of section 4.
Scripting the stub to answer with a `cron` tool call, one call per forced run,
produces the results of section 3; the tool result arrives in the messages of
the following request.

Set `gateway.auth.mode` to `token`, as
`docs/research/openclaw-capability-catalog-and-mcp.md` §13 already records:
under `none` the CLI falls back to the embedded runtime without saying so, and
the embedded runtime registers no `cron` tool at all, which reads exactly like
the owner gate of section 2 and is not it.
