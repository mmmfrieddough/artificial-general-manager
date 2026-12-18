# ADR 0143: No memory plugin loads, so the agent's memory files always reach the prompt

**Status:** Accepted; amends ADR 0019
**Date:** December 18, 2026
**Evidence:** observed against `openclaw` 2026.11.33 from a local run

## Context

The release's memory plugin keeps a trust record for `USER.md` and `MEMORY.md` and leaves a file out of the prompt once a write to it is distrusted. It distrusts a write made after any tool result from an MCP server in the same turn, and one made in a turn the owner did not start. Every lookup this agent makes is an MCP tool, and its contract has it record a directive or an observation as it learns them, often after a lookup or during an event or a job. So the plugin withheld both files from the agent's own saves onward, and every turn ran without the owner's directives and the agent's observations. No error says so: the Gateway logs one warning per file and process, and the deploy's assertions looked only at the files the deployment installs.

The project used nothing else from the plugin. Memory search, dreaming, and the pre-compaction flush were already off, and the agent reads and edits its memory files with the ordinary file tools.

## Decision

`plugins.slots.memory` is `none`, so no memory plugin loads, and the release puts both files in the prompt whatever its trust record says. The deploy asserts that each memory file in the workspace reached the prompt, since this rests on the release's behaviour with no memory plugin rather than on a setting that names it.

Renaming the files so the plugin would not recognise them, and injecting them through this project's own plugin, was considered and rejected: it moves every reference to them and leaves the plugin loaded for nothing.

## Consequences

- What the agent writes to its memory files reaches every later prompt, including what it wrote after reading text other league members control, such as a team name. The contract already holds that an observation never authorises an action.
- A release that withholds memory files without a memory plugin fails the deploy rather than going unnoticed.
