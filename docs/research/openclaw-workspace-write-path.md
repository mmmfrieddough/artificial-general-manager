# OpenClaw workspace write path

**Status:** Observation against the pinned release  
**Checked:** August 21, 2026  
**Related:** `NFR-SEC-013`, `NFR-SEC-015`, `NFR-OPS-005`, `NFR-OPS-007`,
ADR 0019, ADR 0020, ADR 0027, ADR 0034, ADR 0049, `OQ-STATE-02`,
`OQ-OPENCLAW-03`

What it takes to let the deployed agent write `USER.md` and `MEMORY.md`, and
what actually stops it writing anything else. Everything here was observed
against OpenClaw 2026.7.1 (`2d2ddc4`) from the `nix develop .#openclaw` shell.
`docs/research/openclaw-capability-catalog-and-mcp.md` covers the surrounding
catalog behavior and is not repeated.

**The host was macOS and the deployment target is NixOS.** Claims about tool
behavior carry across, being the release's own code path. Claims about
filesystem enforcement do not: those were observed on darwin, and section 9 says
what that leaves open.

## 1. How this was observed

A throwaway configuration through `OPENCLAW_CONFIG_PATH`, state under
`OPENCLAW_STATE_DIR`, and a loopback Gateway on a non-default port under token
auth. No sandbox, no MCP servers, no channels.

Two instruments, because the first one turned out not to measure what it
appeared to:

- **A recording OpenAI-compatible stub** registered through `models.providers`,
  which writes every request body it receives. The `tools` array of that
  request is the effective model-visible catalog by construction. The same stub
  answers with a `tool_calls` response naming one tool and one argument set
  read from a file, so a turn can be driven to invoke any tool deliberately and
  the tool result comes back in the next request's `messages`. Every behavioral
  claim below is read from that tool result.
- **`tools.invoke` over the Gateway protocol**, which was tried first and
  discarded. See the warning in section 2.

## 2. `tools.invoke` does not measure the model's tool surface

`tools.invoke` reported `not_found` with `Tool not available: read` for a tool
that the same configuration was, at that moment, sending to the provider. It
reported the same for `exec`. The tool-policy audit line for those runs named
17 removed tools and did not mention `read`, `write`, `edit`, `apply_patch`,
`exec`, or `process` at all, whereas
`docs/research/openclaw-capability-catalog-and-mcp.md` §3 records 23 including
those.

**Derived:** the invoke path constructs tools without the workspace context the
coding tools are built against, so those tools are never constructed and are
reported absent rather than denied. The reading is the explanation; the
disagreement with the provider request is the observation.

This matters beyond this record. `tools.invoke` is one of the instruments §3 of
that document uses for negative operations, and it cannot distinguish "removed
by policy" from "never constructed in this path". A negative result from it is
not evidence that the model cannot call a tool, and a positive result is not
evidence that it can.

## 3. The filesystem tools reach the model under a positive allowlist

`tools.profile: "minimal"` with `read`, `write`, and `edit` added to
`tools.alsoAllow`, `apply_patch` denied by name, and no `group:fs` entry in
`tools.deny`, put exactly seven tools in the provider request:

```text
edit
memory_get
memory_search
message
read
session_status
write
```

6,576 bytes of tool schema.

**A narrower policy was captured separately.** With `write`
removed from `alsoAllow` and denied by name alongside `apply_patch`, the same
turn produced six tools and 6,121 bytes of schema:

```text
edit
memory_get
memory_search
message
read
session_status
```

`write`, `apply_patch`, and `exec` were all absent.

**The by-name denials hold when the profile is widened.** The run above cannot
show that on its own: under `minimal` neither `write` nor `apply_patch` would
have been granted anyway, so their absence is consistent with the denial doing
nothing. Changing one thing, the profile from `minimal` to `coding`, which
grants all four filesystem tools, distinguishes the two:

| Tool | In `coding` profile | In the request |
|---|---|---|
| `read` | yes | present |
| `edit` | yes | present |
| `write` | yes | **absent** |
| `apply_patch` | yes | **absent** |

So the by-name denial is what removes them, and it survives a widening of the
profile. That is the drift protection the group denial would otherwise have
provided for this group.

**The same run showed the drift protection was incomplete elsewhere.** Widening
to `coding` also admitted `sessions_history`, `sessions_list`, `sessions_send`,
and `sessions_yield`, for ten tools in total. The deny list named
`sessions_spawn` and `subagents` individually but not their four siblings, so
those were held out by the `minimal` profile alone. Naming all six closed it. A
recapture under the narrower policy returned the same six tools with
`session_status` intact, so the addition changes nothing the model sees today;
denying the `sessions` group instead would have removed `session_status`, which
the profile carries deliberately.

**The Gateway warns that these entries are unknown, and the warning is wrong:**

```text
[tools] tools.profile (minimal) allowlist contains unknown entries (read,
write, edit, bundle-mcp). Some entries are shipped core tools but unavailable
in the current runtime/provider/model/config; other entries won't match any
tool unless the plugin is enabled.
```

All three reached the model in the same run that logged this. The line fires at
policy-resolution time, before the core tools are constructed. This is the same
shape as the `bundle-mcp` warning recorded in
`docs/research/openclaw-capability-catalog-and-mcp.md` §4: a message that reads
as though the entry were inert, for an entry that is load-bearing.

## 4. `tools.fs.workspaceOnly` confines the filesystem tools

`tools.fs.workspaceOnly` is `false` by default and restricts `read`, `write`,
`edit`, and `apply_patch` to the agent workspace directory. Set to `true`:

| Operation | Result |
|---|---|
| `read` a file outside the workspace | `Path escapes sandbox root (<workspace>): <path>` |
| `write` a file outside the workspace | `Path escapes sandbox root (<workspace>): <path>` |
| `read` a file inside the workspace | file contents returned |

`apply_patch` carries a second, independent `tools.exec.applyPatch.workspaceOnly`
that defaults to `true`, and an `allowModels` allowlist. It is also gated on the
model being an OpenAI model. Not exercised; it was denied throughout.

## 5. File mode does not protect a workspace file

With the workspace directory writable and `AGENTS.md` at mode 444:

| Operation | Result | File after |
|---|---|---|
| `write` `AGENTS.md` | `Successfully wrote 5 bytes` | replaced |
| `edit` `AGENTS.md`, matching `oldText` | `Successfully replaced 1 block(s)` | modified |

The mode survived the write: the file was still `-r--r--r--` afterwards, with
the new contents. **Derived:** the workspace-scoped operations replace the file
through the workspace root handle rather than opening the existing inode for
writing, so a read-only mode on the file is not consulted.

This is the hazard `docs/research/openclaw-purpose-built-workspace-and-memory.md`
§3 named in the abstract, measured: "a writable parent directory can permit
replacement of a nominally read-only file".

**A per-file immutable attribute did hold.** With the directory still writable
and the darwin `uchg` flag set on `AGENTS.md`:

| Operation | Result |
|---|---|
| `write` `AGENTS.md` | `path is not a regular file under root` |
| `edit` `AGENTS.md` | `path is not a regular file under root` |
| `write` `MEMORY.md` in the same directory | `Successfully wrote 15 bytes` |

So the mixed-permission namespace ADR 0019 describes is achievable, and the
mechanism is per-file immutability rather than mode bits. The Linux equivalent
is `chattr +i` on a filesystem that supports it, or a per-file read-only bind
mount. **Untested:** both, and whether either produces the same refusal through
this code path.

## 6. A read-only workspace root disables the memory writes too

The obvious alternative to section 5 is to make the workspace directory itself
read-only and leave the two memory files writable. It does not work. With the
workspace root at mode 555 and `MEMORY.md` at 644:

| Operation | Result |
|---|---|
| `write` `AGENTS.md` | `path is not a regular file under root` |
| `edit` `AGENTS.md` | `path is not a regular file under root` |
| `write` a new `memory/2026-08-21.md` | `EACCES: permission denied, mkdir '<workspace>/memory'` |
| `write` `MEMORY.md` | `path is not a regular file under root` |
| `edit` `MEMORY.md`, matching `oldText` | `path is not a regular file under root` |

The last two are the finding: the protected arrangement also refuses the writes
it is supposed to permit.

**It is the target's own directory that must be writable, not the root.** With
the root still at 555 and a writable subdirectory inside it, both operations on
a file in that subdirectory succeeded:

| Operation | Result |
|---|---|
| `edit` `mem/NOTES.md` under a 555 root | `Successfully replaced 1 block(s)` |
| `write` `mem/NOTES.md` under a 555 root | `Successfully wrote 8 bytes` |

The subdirectory arrangement does not help a file that has to sit at the
workspace root, and `USER.md` and `MEMORY.md` are recognized as bootstrap files
there: moved elsewhere they leave the injected context.

So a root holding writable bootstrap files cannot itself be made read-only.
Section 5's per-file mechanism is the only one of the two measured here that
protects a sibling file, and new-path creation in such a root stays possible for
any tool that can create one.

## 7. `edit` cannot seed or recover an empty file

`edit` requires the file to exist and requires each `oldText` to match a unique
region of it. Neither condition can be met by an empty file.

| Step | Operation | Result |
|---|---|---|
| C | `edit` an empty `MEMORY.md`, plausible `oldText` | `Could not find the exact text in <path>` |
| D | `edit` an empty `MEMORY.md`, `oldText: ""` | `Missing required parameter: edits` |
| E | `write` the same empty file | `Successfully wrote 18 bytes` |
| F | `edit` replacing all content with `""` | `Successfully replaced 1 block(s)`, file is 0 bytes |
| G | `edit` the now-empty file | `Could not find the exact text in <path>` |
| H | `write` the now-empty file | `Successfully wrote 12 bytes`, recovered |

Step D's message comes from the parameter-validation wrapper rather than from
the tool, which rejects an empty `oldText` separately. Either way an empty
`oldText` is not a way in.

F followed by G is the trapdoor: a file `edit` has reduced to empty cannot be
written again by `edit`, and only a tool that can create or overwrite whole
files recovers it. H is that recovery.

## 8. A created `memory/` note would be retrievable

This is what makes an arbitrary-creation tool consequential rather than merely
untidy, so it is recorded with the rest.

**Derived**, from three places in the release that agree, rather than exercised:
the memory search backend builds two collections, `MEMORY.md` at the workspace
root and `**/*.md` under `<workspace>/memory`; the file lister for the memory
corpus scans `<workspace>/memory`; and the memory host's fact collector walks
the same directory recursively. The retained `memory_search` and `memory_get`
are the tools that read those collections, and both are allowlisted.

Nothing was written to `memory/` and then searched for, which is what would make
this Observed. The three code paths are consistent and none of them consults a
setting that the deployed configuration changes.

### The bundled `session-memory` hook creates one, and no tool is involved

**Observed.** Bundled hooks run unless an entry disables them, and the
configuration this repository ships carried no `hooks` key at all. One change,
the entry below, was made between two runs of `openclaw hooks list`:

| `hooks.internal.entries` | Reported |
|---|---|
| absent | `ready` |
| `session-memory: { "enabled": false }` | `disabled` |

The one requirement the hook declares is the workspace directory, and that
resolves to a default when nothing sets it, so the requirement never withholds
it. Its own bundled documentation says to enable it with a command, which is
what makes the default easy to miss.

On `/new` and `/reset` it writes a transcript excerpt to
`<workspace>/memory/YYYY-MM-DD-HHMM.md`, which is the path above. It runs inside
the Gateway rather than through the model, so the tool catalog does not reach
it: an absent creating tool bounds what the agent can do and says nothing about
what the release does on its own.

Two prompt observations from the same captures, both filed separately as
prompt hygiene rather than write-path concerns. The memory plugin's "Memory
Recall" section, which names the directory outright, appeared in no capture
despite both memory tools being present every time; **Untested:** what
suppresses it, though `memorySearch.provider` set to `none` is the candidate. A
release-injected `## Documentation` block naming `memory/daily notes` appeared
in every capture, including one with no filesystem tools at all.

## 9. What this does not establish

- **Linux filesystem enforcement.** Section 5 and section 6 are darwin. The
  `chattr +i` and per-file bind-mount equivalents are named, not tested, and
  `OQ-STATE-02` is the question they belong to.
- **Sandboxed operation.** No sandbox. The sandbox tool gate is a second
  allowlist that `docs/research/openclaw-capability-catalog-and-mcp.md` §5
  records separately, and it would need `read` and `edit` named again in it.
- **`apply_patch`.** Denied throughout; its two independent workspace guards and
  its model gate are read from configuration types rather than exercised.
- **Retrieval of a created note.** Section 8 is derived from code rather than
  exercised.
- **Concurrency.** Every operation was single and serial. The release wraps
  mutations in a per-path queue; nothing here exercises it.
- **Bootstrap injection of a written file.** Whether a file the agent has just
  rewritten is re-injected at its new size on the next turn was not measured.
  `docs/research/openclaw-assembled-context-and-route-budget.md` §4 covers
  injection and truncation generally.

## 10. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` at a scratch
configuration carrying the section 3 tool policy and `tools.fs.workspaceOnly:
true`, `OPENCLAW_STATE_DIR` at a scratch directory, and
`gateway.auth.token` and `gateway.remote.token` set to the same value so the
CLI can reach the Gateway it started.

Register a loopback `models.providers` entry with `api: "openai-completions"`
pointed at a recording stub, and select it with `agents.defaults.model`. Drive
one tool call per turn:

```console
$ openclaw config validate
$ openclaw gateway run --port <port>
$ openclaw agent --message go --session-key agent:main:<fresh> --json
```

The stub answers the first request of a turn with a `tool_calls` message naming
the tool and arguments under test, and answers the follow-up with plain content
so the turn ends. Read the tool result from the `messages` array of the second
recorded request. A fresh session key per step keeps one step's transcript out
of the next.

Do not use `openclaw gateway call tools.invoke` for any of this. Section 2 is
why.

## 11. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- `tools.fs`, the tool profile, the allowlist, or the deny list is edited.
- The workspace filesystem mechanism chosen under `OQ-STATE-02` changes.
- The deployment host's filesystem changes, since section 5 depends on the
  immutable-attribute support of the filesystem in use.
- Sandboxing is enabled, which adds the second tool gate in section 9.
