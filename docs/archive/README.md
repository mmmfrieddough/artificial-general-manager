# Archived research

Dated observations of the OpenClaw release this project runs on: its capability
catalog, context assembly, session store, hooks, scheduler, and workspace write
path. These were recorded while the deployed host was on the critical path.

**Nothing here is extended.** Read a record when a decision cites it. Do not add
one, and do not re-derive its subject into a new record under
`docs/research/`.

The reason is sequencing rather than quality. These questions are answerable by
running the agent from a checkout, which `README.md` covers and which is now
the order the roadmap asks for: the ESPN reads first, then the local agent, then
the host. A substrate question that comes up during that work is answered by
running it, and the answer belongs in the pull request that needed it.

`docs/research/` remains the live home for the external surfaces this project
cannot run locally and does not control: ESPN's wire behaviour, football data
sources, and draft protocol.

## What is here

| Record | Subject |
| --- | --- |
| `openclaw-capability-catalog-and-mcp.md` | Effective tool catalog, profiles, MCP child behaviour |
| `openclaw-shipped-catalog.md` | The catalog measured against the shipped configuration |
| `openclaw-assembled-context-and-route-budget.md` | Context assembly and the route's real budget |
| `openclaw-context-window-and-compaction.md` | Window sizing and compaction boundaries |
| `openclaw-session-store-compaction.md` | What compaction does to the stored session |
| `openclaw-session-retention-levers.md` | Retention policy, maintenance passes, measured values |
| `openclaw-workspace-write-path.md` | What writes into the workspace, including bundled hooks |
| `openclaw-purpose-built-workspace-and-memory.md` | Workspace layout and the memory layer |
| `openclaw-agent-facing-scheduler.md` | The native scheduler and the heartbeat tick |
| `openclaw-agent-runtime-selection.md` | Runtime selection and its declaration |
| `openclaw-model-runtime-and-context.md` | Embedded runtime and context handling |
| `openclaw-telegram-delivery-and-interaction.md` | Delivery, turn discipline, and the messaging surface |
| `openclaw-subscription-credential-source.md` | What authenticates the subscription route |
| `openclaw-mcp-adapter-packaging.md` | Packaging the stdio adapters |
| `openclaw-release-pin.md` | The pin, and what a release move revalidates |
