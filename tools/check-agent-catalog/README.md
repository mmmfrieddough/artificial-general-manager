# Agent capability surface check

Fails when `openclaw/config/openclaw.json` would widen or silently narrow the
deployed agent's capability surface. Most of that is the model-visible tool
catalog; the rest is what the runtime does on the agent's behalf without the
model asking.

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
| `tools.codeMode` is false | replaces the catalog the model sees with `exec` and `wait`, reaching every tool through code; unset is automatic, which is on for the route's model |
| `group:runtime`, `group:web`, `group:ui`, `group:agents`, `gateway`, `subagents`, and `sessions_spawn` are denied | leaves shell, web, browser, workshop, and subagent facilities one profile change away, and puts the Gateway tool in the catalog outright, since the `minimal` profile admits it |
| `write` and `apply_patch` are denied | leaves both reachable the moment the profile widens, and `write` can create the dated notes the retrieval tools index |
| `group:fs` is **not** denied | removes `read` and `edit`, so the agent can no longer write its memory files |
| `read` and `edit` are allowlisted | the same, from the other side |
| `group:automation` is **not** denied | removes `cron`, so the reconciliation tick can no longer maintain a job |
| `cron` is allowlisted | the same, from the other side |
| `tools.fs.workspaceOnly` is true | lets `read` and `edit` reach the whole filesystem |
| `hooks.internal.enabled` is false | lets the release decide which bundled hooks run, and a per-hook entry map is not the same switch |
| `tools.message.actions.allow` is exactly `[send]` | restores the per-provider id parameters and the delete, edit, poll, react, and topic actions |
| `tools.message.crossContext.allowWithinProvider` is false | lets a turn bound to the owner's conversation send to any other chat the bot is in |
| `tools.message.allowCrossContextSend` is **not** true | returns from the cross-context guard before it reads the rule above, from one deprecated key away |
| `channels.telegram.dmPolicy` is `allowlist` | admits a turn from a stranger, which is what would carry a chat id the messaging tool could then be pointed at |
| `channels.telegram.groupPolicy` is `disabled` | admits a turn from a group, carrying that group's chat id the same way |
| every `mcp.servers` entry excludes `prompts_*` and `resources_*` | admits four tools the server never declared |
| the sandbox gate repeats the allowlist, when sandboxing is on | leaves a sandboxed turn with one tool, succeeding and doing nothing |

The product specification names each prohibited capability, the memory pair,
the scheduler, and the messaging tool's targeting, so none of them moves when
a capability decision moves. What is deliberately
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
hazard: `docs/archive/openclaw-capability-catalog-and-mcp.md` §5 records that
the retained surface has to be written twice "with nothing enforcing that the
two lists agree", and ADR 0049 repeats it. Nothing enforced it until here.

Every rule is measured behavior against the pinned release rather than a reading
of the schema. `docs/archive/openclaw-shipped-catalog.md` carries the captures,
including the server that declares no tools of its own and contributed four. The
two scheduler rules rest on `docs/archive/openclaw-agent-facing-scheduler.md`
instead, whose observations were taken under a policy naming `cron` in the
allowlist and omitting `group:automation` from the denials, which is the shape
the shipped configuration now has.

The hooks rule rests on ADR 0067, and it is the one whose failure is hardest to
see from anywhere else, because `openclaw hooks list` never reads this switch.
`openclaw/config/README.md` carries what does.

The five messaging rules rest on ADR 0066. The three under `tools.message` are
narrower than they look: none removes the addressing parameters from the schema,
and the cross-context pair only bites on a turn bound to an inbound
conversation, so they do nothing on a scheduled or heartbeat wake. They are
asserted because each is a real reduction an edit would undo in silence, not
because any of them confines the tool by itself.

The two channel-policy rules are the ones the confinement actually rests on, and
they are here for a reason that is not the one they were written for. Both read
as inbound settings, so widening either looks like a conversational choice.
What each would also do is admit a turn carrying a chat id the model does not
otherwise have, and a chat it can name is a chat Telegram will deliver to.
