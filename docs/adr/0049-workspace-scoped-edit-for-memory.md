# ADR 0049: The agent writes its memory files with workspace-scoped `read` and `edit`

**Status:** Accepted; amends ADR 0018, ADR 0019, ADR 0020, and ADR 0034; adds
`FR-MEM-012` and `FR-MEM-013`; narrows `NFR-SEC-013`, `NFR-SEC-015`,
`NFR-SEC-012`, `NFR-SEC-014`, `FR-MEM-009`, `FR-COMPACT-009`, and
`FR-COMPACT-010`; supersedes the tool policy recorded under `OQ-OPENCLAW-03`;
constrains `OQ-STATE-02`  
**Date:** August 21, 2026  
**Evidence:** `docs/research/openclaw-workspace-write-path.md`

## Context

ADR 0027 made `USER.md` and `MEMORY.md` the two agent-editable memory layers,
and the deployed operating contract tells the agent they are the files it
writes. The portable configuration gives it no tool that can write them.
`memory_search` and `memory_get` are retrieval only, and the configuration
denies `group:fs`, so `read`, `write`, and `edit` are absent from the
model-visible catalog. As configured the agent cannot record an owner directive
or an observation anywhere.

The pre-compaction memory flush is not a way around it. The flush plan
hardcodes its write path to a dated `memory/` note, and the release
unconditionally re-injects a safety hint naming `MEMORY.md`, `SOUL.md`, and
`AGENTS.md` as read-only into whatever custom prompt it is given. A custom
prompt cannot redirect it or remove that hint, so the flush can only write the
file ADR 0019 excludes. `FR-COMPACT-010` is corrected here to match, since it
specified flush behavior the release cannot deliver.

This is a conflict between two accepted records rather than a configuration
slip. ADR 0020 and `NFR-SEC-015` keep generic filesystem mutation out of the
catalog and make adding to that surface an ADR-level choice. ADR 0019 and
ADR 0027 make these two files agent-writable installation state, and ADR 0020's
own allowlist names "the deliberately retained `MEMORY.md` operations" as
something to allow positively.

Four things measured against the pinned release decide the shape. They are
recorded in full in the evidence record, and three of them contradict what the
surrounding documents assume.

**A positive allowlist reaches these tools**, once the group denial that
currently covers them is dropped and the unwanted members are denied by name
instead. Those by-name denials were then measured against a profile that grants
all four, and they held, so they carry the drift protection the group denial
would have.

**A configuration setting confines them to the workspace.** It defaults to
off. Turned on, a path outside the workspace is refused for both reading and
writing, so a workspace-scoped filesystem tool is not the unbounded mutation
`NFR-SEC-015` prohibits.

**File mode does not protect the other workspace files.** With the workspace
directory writable and `AGENTS.md` read-only by mode, both `write` and `edit`
replaced its contents. A per-file immutable attribute refused both, while a
writable file in the same directory stayed writable.

**A read-only workspace root is not the alternative.** With the root itself
read-only, the same operations were refused on `MEMORY.md` as well, so the
arrangement protects the memory writes out of existence. It is the target's own
directory that must be writable, and the two memory files have to sit at the
workspace root to be injected at all. So the root cannot be closed, which is
what makes per-file immutability load-bearing and leaves creation of new root
paths possible for any tool that can create one.

## Decision

The agent writes `USER.md` and `MEMORY.md` through OpenClaw's own `read` and
`edit` tools, allowlisted by name and confined to the workspace directory.
`write` and `apply_patch` stay out of the catalog. ADR 0027's rejection of a
memory write tool stands, and the rule this settles is `FR-MEM-012`.

### Why not `write`

`edit` cannot create a file. `write` can, and with the workspace root
necessarily writable it can create any path in it, including the dated
`memory/YYYY-MM-DD.md` notes ADR 0019 excluded and ADR 0034 declined to
reopen. Those paths are not inert: the memory search backend indexes
`MEMORY.md` and `**/*.md` under the workspace's `memory` directory, and both
retrieval tools are allowlisted, so a created note becomes reachable and the
hidden journal ADR 0019 rejected reassembles itself. Nothing would announce it.
That last step is derived from three agreeing code paths rather than exercised,
which the evidence record marks.

`edit`'s corresponding cost is the opposite kind. Because it cannot create, it
cannot write into an empty file, and a file it has reduced to empty cannot be
written again by any tool the agent holds. That is a real failure mode and it
is accepted here, because it announces itself: the agent's next write fails
visibly and the repair is one line restored by whoever runs the deployment,
against a file `NFR-OPS-005` already expects to be copied by hand.

ADR 0040 scopes this project's caution to failures that are silent and
expensive, which is what settles the trade.

### What the filesystem has to do

`FR-MEM-013` states what the filesystem must do, and `FR-MEM-009` states that
both memory files ship with placeholder content so the first edit has something
to match. Both follow from the measurements above rather than from preference.

Neither is settled by this record. The mechanism was measured on darwin, and
the Linux equivalent is named rather than tested, so this constrains
`OQ-STATE-02` rather than resolving it. A deployment that cannot obtain per-file
immutability has no boundary here, and that is the condition to check before
building on this decision rather than a detail to discover afterwards.

## Consequences

- The memory layer works, which is what blocked the first deployment from
  complying with its own contract.
- The group denial covering the filesystem tools has to go, because deny beats
  allow and re-adding it would remove `read` and `edit` with it. `NFR-SEC-014`
  now carries that as a standing prohibition, since the repair looks like a
  correction and breaks the memory layer.
- Two more tool schemas enter every request, against a context budget that
  `docs/research/openclaw-capability-catalog-and-mcp.md` §8 already tracks.
- The agent can read every file in its workspace, which is wider than the two
  memory files, though everything in that set is either already injected or
  repository-controlled.
- `NFR-SEC-013`'s absence rule is satisfied for what stays out and is not
  satisfied for what comes in: `edit` can name `AGENTS.md`, and what refuses it
  is the filesystem rather than the absence of a tool. That is the narrowing
  this record makes to `NFR-SEC-015`, and it is the one place in the deployed
  surface where a prohibited operation is refused rather than absent.
- Skill bodies become reachable, which ADR 0028 needs and which nothing else in
  the catalog provides.
- A memory file emptied by the agent stays unwritable until an operator
  restores a line.
- The sandbox tool gate, if sandboxing is ever enabled, needs the same two
  names repeated in it, with nothing enforcing that the two lists agree.

## Reconsideration triggers

Revisit this decision if:

- the emptied-file failure happens more than once, which would make the
  trapdoor a recurring operator cost rather than an accepted edge;
- the immutable-attribute mechanism proves unavailable on the deployed
  filesystem, which would remove the boundary this decision depends on;
- a pinned release gives the memory plugin a write path to the two files, or
  makes the flush target configurable, either of which would be a supported
  facility replacing a custom allowlist;
- skills turn out to be reachable another way, which would remove the strongest
  reason `read` is here; or
- the agent uses `read` for work the design did not intend, which would argue
  for a narrower knowledge path.

## Alternatives rejected

- **`edit` alone, without `read`.** The two memory files are injected every
  turn, so their contents are available without a read tool, and this was the
  smaller surface. It leaves `edit` matching against the injected copy rather
  than the file, and it leaves every skill body unreachable, which ADR 0028
  needs.
- **`read`, `write`, and `edit`.** Removes the seeding requirement and makes an
  emptied file self-healing. Rejected for the reason "Why not `write`" gives.
- **`apply_patch`.** Workspace-confined by default and carrying its own model
  allowlist, which is a better-bounded starting point than either alternative
  above. It also creates and deletes files, and it is gated on the provider
  being OpenAI, which would tie the memory layer to a model choice that ADR 0017
  settled separately and could revisit.
- **A typed memory write tool over MCP.** The only shape that satisfies
  `NFR-SEC-013` exactly, since a tool taking an enumerated layer rather than a
  path cannot name `AGENTS.md` at all. ADR 0027 declined it on a premise that
  has since moved, because ADR 0034 put a write into Fantasy Tools. It is still
  declined: it is a new service surface and a schema for two Markdown files in
  the agent's own workspace, and the filesystem boundary it would avoid has to
  be built correctly anyway for everything else in that directory.
- **Re-enabling the pre-compaction memory flush**, which cannot be pointed at
  either memory file for the reasons the Context gives.
- **A deterministic sweep that re-seeds an emptied memory file.** Machinery to
  defend a visible, one-line failure, and enforcement of memory contents by a
  deterministic component, which `FR-MEM-005` prohibits.
