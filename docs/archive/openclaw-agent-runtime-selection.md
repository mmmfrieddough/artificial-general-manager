# OpenClaw agent runtime selection for the OpenAI route

**Status:** Observation against the pinned release  
**Checked:** August 20, 2026  
**Related:** `FR-REASON-001`, `FR-REASON-002`, ADR 0012, ADR 0017,
`AS-OPENCLAW-04`

Which agent runtime the release picks for an OpenAI model, what moves that
choice, and what the deployed configuration has to say to hold it still.
Observed against OpenClaw 2026.7.1 (`2d2ddc4`) from the `nix develop .#openclaw`
shell. `docs/archive/openclaw-capability-catalog-and-mcp.md` §9 records the
subscription route this refines.

## 1. How this was observed

Three instruments, and section 3 is where the first two meet.

The first calls the release's own selection functions directly under `node`,
against the repository's `openclaw/config/openclaw.json` with the fields each
case names mutated. `resolveAgentHarnessPolicy` answers which runtime the
configuration resolves to and what named that runtime; `selectAgentHarness`
answers which harness a run would then get. Both come from the modules the run
path imports.

The second runs the Gateway on a loopback port under token auth and drives one
turn through `chat.send`. Its configuration is a copy of the same file with five
changes: the channels removed, the MCP servers disabled, `gateway.auth.mode` set
to `token`, the provider base URL pointed at a port nothing listens on, and the
provider `api` set to `openai-completions`, since the subscription adapter has
no credential here to run under. So the transport under those two rows is not
the deployed one, and a run reaching the model fails visibly at a refused
connection. Two runs, differing in the declared runtime id and nothing else.

The third is the same Gateway against the deployed provider block unaltered:
the real endpoint, the subscription adapter, and the declared runtime together.

## 2. The runtime is chosen from the base URL when nothing declares it

**Observed.** The release resolves a runtime id from `agentRuntime.id`, read
from four places in this order: an `agents.defaults.models` entry matching the
model exactly, the provider's own `models[]` entry, an `agents.defaults.models`
entry matching `openai/*`, and last `models.providers.<id>.agentRuntime`. The
first three were set to `codex` in turn against a provider declaring `openclaw`,
with the legacy `agents.defaults.agentRuntime` as a fourth case. So a per-model
entry added later defeats a provider-level declaration, and the deployed
`models[]` entry carries no `agentRuntime` today.

| Configuration, on top of the provider declaring `openclaw` | Resolved runtime | Source |
| --- | --- | --- |
| nothing added (repository file) | `openclaw` | provider |
| `models[]` entry names `codex` | `codex` | model |
| `agents.defaults.models["openai/gpt-5.6-sol"]` names `codex` | `codex` | model |
| `agents.defaults.models["openai/*"]` names `codex` | `codex` | model |
| `agents.defaults.agentRuntime` names `codex` | `openclaw` | provider |

Where no such key exists anywhere, the resolution is `auto` with source
`implicit`, and one further rule applies to OpenAI:
`openAIProviderUsesCodexRuntimeByDefault` turns `auto` into `codex` when the
provider id normalizes to `openai` **and** the base URL is the official one. A
custom base URL is what suppresses that default; the release's own comment on
the function says so.

The battery, against the repository configuration with the fields each row
names changed:

| Configuration | Resolved runtime | Source | Harness |
| --- | --- | --- | --- |
| repository file | `openclaw` | provider | `openclaw` |
| declaration removed | `auto` | implicit | `openclaw` |
| declaration removed, official base URL | `codex` | implicit | `openclaw` |
| declaration removed, no base URL | `codex` | implicit | `openclaw` |
| declaration removed, official base URL, `plugins.allow` emptied | `codex` | implicit | `openclaw` |
| official base URL, declaration kept | `openclaw` | provider | `openclaw` |
| declaration names `codex` | `codex` | provider | throws |

The repository configuration carries `https://chatgpt.com/backend-api/codex`,
which is the subscription endpoint rather than a runtime choice, so before the
declaration the resolution rested on an address chosen for authentication: rows
two and three differ only in that address, and swapping it moves the resolved
runtime from `auto` to `codex` with no error anywhere. The harness column did
not move with it, for the reason section 4 gives.

**Inferred:** that the same holds for any future OpenAI-compatible provider
registered under an id normalizing to `openai`. Only the ids in the table above
were run.

## 3. A declared runtime fails loudly; an inferred one falls back quietly

**Observed.** The harness column above has one throw in it, and its position is
the finding. `selectAgentHarnessDecision` treats a runtime it cannot satisfy in
two different ways:

- resolved `codex` with source `implicit`, and no Codex harness registered:
  selection returns the embedded harness with an internal reason of
  `implicit_plugin_unavailable_openclaw`. No error, no warning, no log line
  naming the substitution.
- resolved `codex` with source `provider` or `model`, and no Codex harness
  registered: `MissingAgentHarnessError`.

The Gateway runs confirm this is the path a turn takes, not only the path the
functions describe. One turn under a declared `openclaw`:

```
[provider-transport-fetch] [model-fetch] start provider=openai api=openai-completions model=gpt-5.6-sol method=POST url=http://127.0.0.1:19399/v1/chat/completions
[provider-transport-fetch] [model-fetch] error provider=openai ... causeCode=ECONNREFUSED message=fetch failed
Embedded agent failed before reply: LLM request failed: network connection error.
```

The same turn under a declared `codex`, with the runtime id the only difference:

```
Embedded agent failed before reply: Requested agent harness "codex" is not registered.
```

No `model-fetch` line appears in the second run at all: selection happens before
the model is called, so a route that cannot be honored stops there rather than
running somewhere else. Had the declaration not reached the run path, the second
run would have produced the first run's transport error.

## 4. What the release would need before the quiet path bites

**Observed.** No plugin in the pinned closure declares an `agentHarness`
runtime, and `openclaw models auth login` is the only path that ships a Codex
credential. The `codex-supervisor` extension is a tool plugin, not a harness.
So today an implicit `codex` resolution reaches the fallback above and the route
stays embedded regardless.

**Observed.** `plugins.allow` is what keeps it that way from the other
direction. `restrictiveAllowlistOmitsPlugin` treats a non-empty allowlist that
omits an id as a refusal, so the deployed `["openai"]` blocks the runtime from
allowing the Codex plugin on its own; an **empty** allowlist is not restrictive
by that test, and the release then adds `codex` to the allowlist itself before
loading the harness. Emptying the list therefore widens the runtime rather than
narrowing it.

**Inferred:** that with a Codex harness registered, an implicit `codex`
resolution selects it and the route changes with no error, since selection
returns the first supporting plugin harness before considering the embedded one.
Nothing here registered such a harness, so the branch was not run.

## 5. The declared runtime carries the deployed route

**Observed.** Neither run above could exercise the transport the deployment
ships, because neither carried a credential. A third did, against the provider
block exactly as the repository holds it: `openai-chatgpt-responses`, the
subscription endpoint, and `agentRuntime.id` naming `openclaw`.

```
[model-fetch] start provider=openai api=openai-chatgpt-responses model=gpt-5.6-sol method=POST url=https://chatgpt.com/backend-api/codex/responses
[model-fetch] response provider=openai api=openai-chatgpt-responses model=gpt-5.6-sol status=200 elapsedMs=1687
```

A declared runtime is therefore compatible with subscription auth on the real
adapter, which is the one combination the earlier rows left open.

The credential was not OpenClaw's own. The state directory was created fresh for
this run and its auth store held no profile before it or after it, so what
authenticated came from outside the state directory entirely. Which store that
is, and whether it travels, is an `AS-OPENCLAW-04` question rather than a
runtime-selection one; [docs/open-questions.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/open-questions.md) carries it.

## 6. The type comment disagrees with the code

**Observed.** The release's own type for the key reads: "Agent runtime id.
Omitted uses `openclaw`; `auto` opts into plugin harness auto-selection." The
first clause is wrong about the resolution for this provider. Omitting the key
produces `auto`, and for OpenAI on an official base URL `auto` produces `codex`.

The comment happens to describe today's outcome, but only because section 4's
fallback catches it, so it describes one state of the closure rather than the
mechanism.

## 7. What this does not establish

- **The Codex harness itself**, which sections 2 and 4 mark inferred. Every
  claim about what a registered harness would do is read from the selection
  code.
- **Renewal.** Section 5's turn authenticated on a credential already present.
  Whether it refreshes unattended, and for how long, was not observed and needs
  elapsed time rather than another run.
- **Anything about a second machine.** Every run here shared one host, one
  filesystem, and one egress address.
- **Session and live-switch overrides.** A stored per-session runtime override
  takes precedence over the configured policy. No run here set one.
- **Reasoning effort.** The Gateway reports `thinking=low` for this
  configuration, which is not the level the earlier record observed under the
  subscription route. Nothing here varied it.

## 8. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_STATE_DIR` and
`OPENCLAW_CONFIG_PATH` at scratch paths and an `installation.json` beside the
configuration. The direct instrument imports `resolveAgentHarnessPolicy` and
`selectAgentHarness` from the release's `dist` and calls them with `provider`,
`modelId`, and the parsed configuration, with `$include` dropped.

The Gateway instrument runs in two configurations. Both drop the channels,
disable the MCP servers, and set `gateway.auth.mode` to `token`, without which
the Gateway refuses to start on the missing bot token. Section 3's pair
additionally points the base URL at a dead port and sets `api` to
`openai-completions`, so a run reaching the model fails at the transport instead
of at the endpoint. Section 5's run changes neither and reaches the endpoint.

```console
$ openclaw config validate
$ openclaw gateway run --port 19171
$ openclaw gateway call chat.send --url ws://127.0.0.1:19171 --token <token> \
    --params '{"message":"say ok","sessionKey":"agent:main:probe","idempotencyKey":"probe-1"}' \
    --expect-final
```

The turn's outcome is in the Gateway's own log rather than in the `chat.send`
reply, which returns as soon as the run starts.

## 9. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- The provider id, the base URL, or the runtime adapter changes.
- A plugin declaring an `agentHarness` runtime enters the closure or the
  allowlist.
- `plugins.allow` is emptied or removed.
