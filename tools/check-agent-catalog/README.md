# Agent capability surface check

Fails when `openclaw/config/openclaw.json` would widen or silently narrow the
deployed agent's model-visible tool catalog.

```bash
python3 check.py
```

Python standard library only, and it anchors its own path, so it runs from any
directory. An optional argument checks a different configuration instead, which
is what `tests/test_agent_catalog.py` uses. Exit status 1 lists every violation
with the consequence it carries.

## What it covers

| Rule | What the edit does instead |
| --- | --- |
| `tools.profile` is `minimal` | admits the whole coding surface, and every denial below becomes the only thing holding it out |
| `tools.toolSearch` is false | gives the model a route to the tools the profile removed |
| `group:runtime`, `group:web`, `group:ui`, `group:agents`, `subagents`, and `sessions_spawn` are denied | leaves shell, web, browser, workshop, and subagent facilities one profile change away |
| `write` and `apply_patch` are denied | leaves both reachable the moment the profile widens, and `write` can create the dated notes the retrieval tools index |
| `group:fs` is **not** denied | removes `read` and `edit`, so the agent can no longer write its memory files |
| `read` and `edit` are allowlisted | the same, from the other side |
| `tools.fs.workspaceOnly` is true | lets `read` and `edit` reach the whole filesystem |
| every `mcp.servers` entry excludes `prompts_*` and `resources_*` | admits four tools the server never declared |
| the sandbox gate repeats the allowlist, when sandboxing is on | leaves a sandboxed turn with one tool, succeeding and doing nothing |

`NFR-SEC-015` names each prohibited capability and `FR-MEM-012` the memory pair,
so none of them moves when a capability decision moves. What is deliberately
unasserted is which semantic tools the agent holds and the rest of the deny
list, both of which do.

## Why

Absence from the catalog is the primary control for anything the deployed agent
must not do, and `docs/testing-strategy.md` §1 admits a check only where the
failure is silent. Every rule here qualifies: the runtime starts, the turn
succeeds, and the difference is a capability the design excluded or one it
counted on.

Three edits that are just as easy to make are **not** here, because their
failure announces itself on the first request. Dropping `bundle-mcp` from the
allowlist, denying `group:plugins`, and turning plugin loading off each remove
every MCP tool, which is every fantasy operation the agent has.
`openclaw/config/README.md` carries them as prose, which is the right place for
a loud trap.

The sandbox rule is the one that closes a written obligation rather than a
hazard: `docs/research/openclaw-capability-catalog-and-mcp.md` §5 records that
the retained surface has to be written twice "with nothing enforcing that the
two lists agree", and ADR 0049 repeats it. Nothing enforced it until here.

Every rule is measured behavior against the pinned release rather than a reading
of the schema. `docs/research/openclaw-shipped-catalog.md` carries the captures,
including the server that declares no tools of its own and contributed four.
