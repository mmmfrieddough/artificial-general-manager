# What authenticates the OpenClaw subscription route

**Status:** Observation against the pinned release  
**Checked:** August 20, 2026  
**Related:** `FR-REASON-001`, ADR 0017, ADR 0031, `AS-OPENCLAW-04`

Which store supplies the OpenAI credential a turn authenticates with, and
whether it survives being moved. Observed against OpenClaw 2026.7.1 (`2d2ddc4`)
from the `nix develop .#openclaw` shell, on macOS. `AS-OPENCLAW-04` assumes the
post-login credential is capturable once, held by the deployment system, and
rehydratable onto a rebuilt host; this addresses what there is to capture.

## 1. How this was observed

A Gateway on a loopback port under token auth, driven with one `chat.send` turn,
against the deployed provider block unaltered: the subscription endpoint,
`openai-chatgpt-responses`, and the declared embedded runtime. The copy of the
configuration drops the channels and disables the MCP servers, neither of which
touches provider auth.

Three runs, each on a state directory created immediately beforehand, differing
only in where the Codex CLI home pointed. No interactive login was performed at
any point, and no `openclaw models auth login` was run.

| Run | `CODEX_HOME` | Result |
| --- | --- | --- |
| A | unset, so the default `~/.codex` | `200` from the endpoint |
| C | a directory created empty | `ProviderAuthError`, no request issued |
| D | a scratch directory holding a copy of `auth.json` | `200` from the endpoint |

## 2. OpenClaw's own auth store is empty throughout

**Observed.** `openclaw models status` reported `Providers w/ OAuth/tokens (0)`
and `OAuth/token status: none` against runs A and D, after each had completed a
turn. The store it names, `<state>/agents/main/agent/openclaw-agent.sqlite`, was
created by the run and held no profile before the turn or after it.

So nothing OpenClaw persists is what authenticated. Capturing that store and
rehydrating it, which is the shape `AS-OPENCLAW-04` describes, would carry an
empty database on this route.

**Observed, and worth separating from the above.** `openclaw models status` is
not a valid instrument for this question. It reported `none` for the very state
directory whose turn then succeeded, because it reads the persisted store and
does not consult the external CLI sync the run uses. Only a completed turn
distinguishes the cases here, which is why every row in section 1 is one.

## 3. The credential is a file, and the file travels

**Observed.** Run C is the control that matters: with the Codex home pointed at
an empty directory, the turn failed at
`ProviderAuthError: No API key found for provider "openai"` and issued no
provider request at all. Nothing outside the Codex home supplies this route, so
there is no environment variable, no ambient session, and no path-independent
keychain entry standing behind it.

Run D then moves the file. A copy of `auth.json` alone, in a scratch directory
named by `CODEX_HOME`, authenticated. The release derives its keychain account
as `cli|` followed by the first 16 hex characters of the SHA-256 of the Codex
home path, so a copy at a different path addresses a different account. Taken
with run C, the macOS keychain cannot be what supplied run D, and the file is
sufficient by itself.

Had the credential been device- or keychain-bound, run D would have failed
exactly as run C did.

## 4. What this means for a rebuild

**Derived.** On this route the deployment holds one file, not a database. It is
the same shape as the bot token already is: a secret written to the host at
deploy time, with the Codex home pointed at it. No interactive login is needed
at rebuild for the credential to be present, and `ADR 0031`'s single-action
deploy does not acquire an asterisk for this reason.

Two things that does not settle. A native `openclaw models auth login` would
persist into the agent SQLite instead, which is a different store with a
different answer, and it remains the path nothing here exercised. And presence
is not durability: section 5.

## 5. What this does not establish

- **A different machine.** All three runs shared one host, one filesystem, one
  operating system, and one egress address. Server-side binding to a device or
  an address would not show here, and that is the dimension a deployed host
  answers.
- **Renewal.** Every run used a credential already present and none observed a
  refresh. Whether it renews unattended, and for how long a moved copy stays
  valid, needs elapsed time rather than another run.
- **The native login path.** Untested, and it needs a terminal.
- **Whether provider terms permit it.** Not an empirical question, and nothing
  here bears on it.
- **Linux.** The keychain reasoning in section 3 is macOS-specific. A host
  without one narrows the possibilities rather than widening them, but it was
  not run.

## 6. Reproducing this

Inside `nix develop .#openclaw`, with a copy of `openclaw/config/openclaw.json`
whose channels are removed and MCP servers disabled, `gateway.auth.mode` set to
`token`, and the provider block untouched. Point `OPENCLAW_STATE_DIR` at a
directory created for the run, vary `CODEX_HOME`, and drive one turn:

```console
$ openclaw gateway run --port 19174
$ openclaw gateway call chat.send --url ws://127.0.0.1:19174 --token <token> \
    --params '{"message":"say ok","sessionKey":"agent:main:probe","idempotencyKey":"probe-1"}' \
    --expect-final
```

The outcome is in the Gateway's log rather than the reply. A `model-fetch`
line reaching `status=200` is the positive result; `ProviderAuthError` with no
`model-fetch` line at all is the negative one.

## 7. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- The provider id, the base URL, or the runtime adapter changes.
- A credential is established by `openclaw models auth login` rather than by the
  Codex CLI, which persists to a different store.
- The deployment stops running as a user whose `HOME` reaches a Codex home.
