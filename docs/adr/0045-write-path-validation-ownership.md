# ADR 0045: Write-path validation is input schema and upstream classification

**Status:** Accepted; resolves `OQ-ARCH-01`, removes `FR-WRITE-009`; extended to
runtime judgment by ADR 0048; its condition on a new write capability withdrawn
by ADR 0120  
**Date:** August 18, 2026  
**Evidence:** `docs/research/espn-draft-api.md` §5.1 and §6

## Context

`OQ-ARCH-01` asked for the exact API and ownership split among fantasy-domain
move legality, ESPN state and version checks, ESPN wire validation, and MCP
input validation. Three documents described an intended layering of engine for
domain legality, `espn-fantasy` for upstream and wire checks, and MCP for input
policy, each marking it an assumption rather than an accepted contract.

The write flow in `docs/architecture.md` §5.3 listed input, domain, and upstream
validation layers running before one submission. The required dependency
direction in §4.1 puts the engine out of reach of that path: `fantasy-engine` is
imported only by `fantasy-tools-mcp`, a separate stdio child process, and it
must not import `espn-fantasy`. No component sees both the domain rules and the
ESPN submission.

## Decision

The engine stays pure and off the write path. Nothing imports it into the
process that holds ESPN credentials.

Domain legality is a property of how a candidate was produced rather than a gate
before submission. The engine enumerates the legal set and the optimizer selects
within it, so an action arriving at the write path already came from that set.

The write path carries two responsibilities. The MCP adapter validates the tool
schema and enforces the global write disable. The ESPN integration reloads state
before submission, builds the wire payload, submits, and classifies the
response.

There is no pre-submit conflict check. `FR-WRITE-009` is removed and no document
should cite it afterwards.

`FR-WRITE-008` is retained on different grounds than the ones it was written
for. On a surface that replaces whole state, a write must reload to avoid
destroying state it did not intend to send. The reason is payload correctness
rather than conflict detection.

The only characterized surface behaves that way: it offers no move, insert, or
delete primitive and truncates what a partial payload omits
(`docs/research/espn-draft-api.md` §5.1). The lineup surface is uncharacterized
while `OQ-ESPN-02` is open. Should it accept a delta, the reload stops being
load-bearing for that write, and the requirement is worth revisiting then.

## Consequences

- The three-way split `OQ-ARCH-01` asked for does not exist, because two of its
  three layers have no presence on the write path.
- Legality correctness rests on candidate generation. A write path fed a
  candidate from anywhere other than the engine has no domain check behind it,
  and preserving that condition is what a new write capability must argue.
- ESPN is the legality backstop, and its refusal is read rather than
  anticipated. `FR-WRITE-013` governs how that response is classified.
- A state change between decision and submission reaches the agent as ordinary
  event delivery and a later read rather than as a typed conflict result.
- State fingerprints serve calculation and reasoning. Nothing on the write path
  compares them.

## Rationale

A conflict check on the write path fails on two independent grounds, either of
which is sufficient.

Its scope cannot be defined. For a drop, almost any change could bear on whether
the decision still holds: an injury elsewhere on the roster, a claim clearing, a
projection moving. Comparing everything fails on every write and teaches its
reader to ignore it. Comparing a chosen subset means deciding what relates to
what, which is judgment, and judgment belongs in the turn rather than in a
library.

Its window is arbitrary. The check guards the seconds between the decision and
the submission. The same fact changing a minute later leaves the action exactly
as wrong, and nothing catches that either. Protection over an arbitrary slice of
a continuous risk is the appearance of a guarantee rather than one.

The lost-update case is different in kind, because there the window is the whole
risk rather than a slice of it: a whole-state write can revert a change the
owner made from another client. It is still not enough to carry the requirement.
Sending deltas would remove that hazard structurally, and the surface that has
been characterized offers no delta primitive, so the option is unavailable
exactly where the evidence is.

Removing the domain gate rests on the failure being loud rather than on an
argument that it cannot happen. An illegal write is refused upstream with a
legible reason, or it lands and is visible in the next read. ADR 0040 scopes
verification to failures that are silent and expensive, and this one is neither.

Keeping the engine off the write path does cost a guarantee. The hop from
candidate to submission is a workflow convention rather than a mechanism, and an
agent that skips it meets no deterministic barrier. `FR-WRITE-007` asks for
validation appropriate to the capability rather than for a gate, and the
alternative is importing a pure library into the credentialed process to
re-check a property the candidate already had.

## Alternatives rejected

- **Import the engine into the ESPN MCP adapter or into the ESPN integration.**
  This buys a deterministic barrier in front of the submission, at the cost of
  re-checking legality that candidate generation already established and
  coupling two packages that are independently packageable today.
- **Keep `FR-WRITE-009` for irreversible writes only.** The scope and window
  objections apply to a drop exactly as they apply to a lineup change.
  Irreversibility raises the cost of being wrong without making the check able
  to tell.
- **Wait for live write evidence before deciding.** The test league makes the
  lineup surface observable now, so this is a genuine option rather than the
  circular one it would have been when the evidence could only come through the
  write path this question gates. Declined because the load-bearing arguments do
  not turn on what a probe would return: the routing follows from the dependency
  direction, and both objections to a conflict check are about that check's own
  structure. Evidence would sharpen one premise, that an illegal write fails
  loudly, and `OQ-ESPN-02` is where it lands when someone takes it.
