# The shipped configuration's effective catalog

**Status:** Observation against the pinned release
**Checked:** August 21, 2026
**Related:** `NFR-SEC-013`, `NFR-SEC-014`, `NFR-SEC-015`, `FR-MEM-012`,
ADR 0020, ADR 0042, ADR 0049, `OQ-OPENCLAW-03`

The two records before this one measured lab policies:
`docs/research/openclaw-capability-catalog-and-mcp.md` §3 a ten-tool
configuration built for the exercise, and
`docs/research/openclaw-workspace-write-path.md` §3 a six-tool one with no MCP
servers. Neither is the file the deployment installs. This one runs
`openclaw/config/openclaw.json` itself, which is what ADR 0042 set out to make
possible, and it is the capture the deny-list edit's own revalidation trigger
asks for.

Everything here was observed on the date above against OpenClaw 2026.7.1
(`2d2ddc4`) from the `nix develop .#openclaw` shell.

## 1. How this was observed

The shipped configuration, with three substitutions and nothing else changed:

- the two `$include` values inlined, since `installation.json` is not tracked;
- `channels.telegram.enabled: false`, because a capture needs no bot token and
  a second long poller on the real one would contend for its update stream;
- `models.providers.openai` repointed at a loopback recording stub with
  `api: "openai-completions"`, which is the instrument.

The stub records every request body and answers with plain content so the turn
ends. The `tools` array of that body is the effective model-visible catalog by
construction. One turn per variant, each on a fresh session key, driven with
`openclaw agent --message go`.

**The runs went through the CLI's embedded runtime rather than the Gateway.**
The command reports `transport: embedded, fallbackFrom: gateway` and the
Gateway's own log shows no run, so this is the embedded path even though a
Gateway was up under token auth.
`docs/research/openclaw-capability-catalog-and-mcp.md` §3 found the two routes
produce the same catalog; that equivalence is carried over rather than
re-established here.

## 2. The shipped catalog is seven tools

**Observed.** 6,247 bytes of tool schema.

```text
edit
espn-fantasy__espn_get_auth_status
memory_get
memory_search
message
read
session_status
```

`session_status` is there without appearing in the allowlist, because the
`minimal` profile carries it. `espn-fantasy__espn_get_auth_status` is the one
tool that server's `toolFilter.include` admits. `fantasy-tools` launched and
declared none of its own yet, which `openclaw mcp probe --json` reports as
`tools: 0` rather than as a failure, and `fantasy-data` is disabled.

Absent: `write`, `apply_patch`, `exec`, every web, browser, media, node, goal,
and subagent tool, and the six `sessions_*` siblings.

The bundled plugins' own file-transfer and inference tools are absent too, and
this run does not establish why. Section 4's argument applies to them and its
run does not: that capture contains no plugin-owned tool to discriminate on.
`docs/research/openclaw-capability-catalog-and-mcp.md` §4 is where the
distinction was drawn for those five names, and they are carried from it
unchanged.

## 3. The catalog before this change was five tools

**Observed.** The same capture against the tools block as it stood before,
which denied `group:fs` and allowlisted neither filesystem tool:

```text
espn-fantasy__espn_get_auth_status
memory_get
memory_search
message
session_status
```

`read` and `edit` are the whole difference, which is the admission ADR 0049
decided and the gap that left the agent unable to write the two memory files
its operating contract names.

## 4. The by-name denials hold when the profile widens

The section 2 run cannot show this on its own: under `minimal` neither `write`
nor `apply_patch` would have been granted anyway, so their absence is equally
consistent with the denial doing nothing. Changing one thing, the profile from
`minimal` to `coding`, distinguishes them.

**Observed.** The same seven tools, unchanged. `write`, `apply_patch`, and the
four `sessions_*` siblings a widened profile grants all stayed out, so the
by-name denials carry the drift protection that dropping `group:fs` gives up.

## 5. A server that declares no tools still contributes four

**Observed.** With `toolFilter.exclude` removed from both server entries and
nothing else changed, the catalog went from seven tools to eleven:

```text
fantasy-tools__prompts_get
fantasy-tools__prompts_list
fantasy-tools__resources_list
fantasy-tools__resources_read
```

Those four came from the server whose `tools: 0` section 2 records. `openclaw
mcp probe --json` reports `prompts: true` and `resources: true` for both
servers, which the Python SDK advertises whether or not a server serves
anything through them.

`espn-fantasy` contributed nothing extra, because its `toolFilter.include` is a
positive allowlist and the four undeclared names are not in it. So the
exclusion is load-bearing exactly on a server that has only an exclusion, which
is every adapter that has not yet named its own tools.

## 6. What this does not establish

- **The Gateway route**, for the reason section 1 gives.
- **The real provider.** The subscription route adds roughly 4,500 characters
  of preamble and, at the earlier record's capture, no tools;
  nothing here re-checks that.
- **The Telegram channel**, disabled for the capture.
- **Sandboxing.** Off, and its tool gate is a second allowlist that would need
  `read` and `edit` named again in it.
- **Invocation.** Every tool here is a catalog entry rather than a call. That
  `edit` is confined to the workspace is `tools.fs.workspaceOnly`, measured in
  `docs/research/openclaw-workspace-write-path.md` §4 rather than here.
- **The five plugin-owned denials**, for the reason section 2 gives.
- **The messaging tool's addressing scope.** Unchanged by this capture and
  still the gap `docs/research/openclaw-capability-catalog-and-mcp.md` §10
  records.

## 7. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` at a copy of
`openclaw/config/openclaw.json` carrying the three section 1 substitutions,
`OPENCLAW_STATE_DIR` at a scratch directory, and the workspace pointed at a
scratch copy so the release cannot seed into the tracked one. The MCP servers
resolve as bare commands, so `.venv/bin` has to be on `PATH`.

```console
$ openclaw config validate
$ openclaw mcp probe --json
$ openclaw agent --message go --session-key agent:main:<fresh> --json
```

Read the `tools` array of the request the stub recorded. A fresh session key
per variant keeps one variant's transcript out of the next.

## 8. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- The tool profile, the allowlist, the deny list, or `tools.fs` is edited.
- An MCP server is added, enabled, or gains tools of its own.
- Sandboxing is enabled, which adds the second tool gate.
