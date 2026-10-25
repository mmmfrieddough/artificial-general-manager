# ADR 0040: Verification is scoped to failures that are silent and expensive

**Status:** Accepted; its write-path safety list narrowed by ADR 0048, and its
governing rule replaced by ADR 0084, which leaves tests of code unargued and
keeps the bar for checks over text
**Date:** August 15, 2026
**Supersedes the verification program in:** `docs/testing-strategy.md` as it
stood before this record; retires the `STR-EX-*` identifier namespace  
**Amended:** August 17, 2026 by ADR 0044: captures are not committed, so the
retained sanitization rules govern hand-written fixtures

## Context

The verification plan grew across the design phase without being reviewed
against the project's scope. By August 2026 it consisted of a 1255-line
`docs/testing-strategy.md`, an 84-row `STR-EX-*` manual exercise table in
`docs/strategy-spec.md` §11, a separate 108-bullet manual exercise list in
`docs/testing-strategy.md` §2.5 with no shared identifiers and no
cross-reference to the first, 21 numbered first-release acceptance criteria in
`docs/product-spec.md` §8.1, five further gate sets in [docs/roadmap.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/roadmap.md) §3,
and a resolution-evidence obligation attached to each of roughly forty `OQ-`
and `AS-` entries.

Among the standing requirements were three bespoke validators checking prose
against prose: a strategy-coverage check resolving every section of a
1900-line specification to a runtime destination, a mechanics manifest and
generation validator, and a context-plan field and size validator. The
strategy validator shipped with a paragraph in the living document warning
implementers how to avoid false failures from it.

None of this had been built. The only test suite in the repository was the
draft harness's fidelity check.

Two facts make the plan wrong in kind rather than merely ambitious. This is a
single installation with a single user, where assurance beyond what ordinary
use reveals buys nothing. And the system has a hard external deadline — it
must work before the season it exists to manage — against a delivery sequence
of fourteen steps.

There is a third, less obvious problem. Agents perform essentially all
implementation here, and the owner is present at two moments. A verification
plan that cannot be satisfied inside a task is not a slow plan; it is one that
gets skipped, leaving pull-request review by reading as the only real gate.

## Decision

**A test earns its place when the failure it catches is silent and
expensive.** Not formal versus informal, not unit versus integration, not
automated versus manual: whether the failure announces itself.

A broken parser raises. A failed deploy does not come up. A wrong lineup
recommendation is visible in the message the owner is reading. A mis-shaped
MCP response fails at the call site. Catching a loud failure with a test buys
minutes of debugging and costs permanent maintenance.

What survives:

**Unit tests on the deterministic core** — `fantasy-engine` scoring,
eligibility, lineup legality, and optimizer output; `espn-fantasy` response
parsing into normalized models; the reference renderer's deterministic output.
Scoped by that statement rather than by a written-in-advance checklist.

**Three standing checks** — secret and credential scanning, `ruff`, and
`mypy` on public and cross-package interfaces.

**Verification by use** — the assistant runs against the owner's real league,
read-only, and the owner watches what it does. This is the release gate for
model behavior.

**A four-stage write rollout** — reads, dry-run, one reversible live lineup
change, then remaining categories as the workflows needing them are built.

What is removed: both manual behavioral catalogs, the three bespoke
validators, the OpenClaw and ESPN contract suites, the integration scenario
list, the infrastructure test list, the labeled fixture program, and the
automated end-to-end paths.

Work described by the removed contract and integration suites still happens.
It is discovery — done once, by hand, when the behavior is configured or first
observed — and its output is a dated note in `docs/research/`, which
`AGENTS.md` already establishes as the home for observations that authorize no
feature.

## Alternatives considered

**Keep the plan and build it incrementally.** Rejected on the deadline. The
plan's own volume is the argument: 150 manual exercises across two lists is
not a thing anyone works through before a release, so retaining it means
retaining a document that describes work nobody does — which is worse than
removing it, because it makes the release gates unfalsifiable.

**Retain fixture-replay contract tests for ESPN and drop everything else.**
The strongest alternative, and the one most likely to be revisited. ESPN is
undocumented and drifts between seasons, and a replay suite would catch a
changed field before it reached production. Rejected because ESPN drift is
loud under the governing rule, the RM-02 seasonal audit re-validates against
the live surface, and a fixture
corpus captured in August proves only what August looked like. The cost of
being wrong here is a visible parse failure during a week the owner is using
the system, not a silent wrong answer.

**Merge the two manual exercise catalogs rather than deleting both.**
Rejected. Reconciliation produces one list of roughly 150 items and solves
neither the volume problem nor the enforcement problem — nothing fails when a
release skips them. Where an exercise was genuinely load-bearing it was
encoding a rule the prompt should state, and that rule already lives in
`docs/strategy-spec.md`'s procedure text.

**Automated evaluation of agent behavior.** Already rejected before this
record and re-affirmed by it: automated project tests do not invoke an LLM.
This decision removes the manual catalog that stood in for the automated
harness, leaving observation of the real system as the method.

**Keep the static checks and drop only the tests.** Rejected as backwards. The
bespoke validators are the most project-specific and least transferable part
of the plan, and they check documents that change constantly during design —
the highest-friction, lowest-yield category.

## Consequences

- `docs/testing-strategy.md` is rewritten rather than edited. Seven of its
  nine sections are removed or substantially narrowed.
- The `STR-EX-*` namespace is retired and `docs/strategy-spec.md` §11 is
  deleted. No document should cite an `STR-EX` identifier afterwards.
- `docs/strategy-spec.md` §9's claim that its artifact map is exhaustive loses
  its enforcement. The map remains an accurate statement of intent and a
  useful authoring discipline; nothing detects a block that belongs to neither
  category, and the failure that produces — strategy prose with no runtime
  destination — is accepted as reviewable by reading.
- The RM-02 seasonal audit can no longer cite passing contract
  tests as completion evidence, and rests on current-season captures and a
  live re-check of the fields released capabilities depend on.
- Capabilities that cannot be exercised before the season — waiver processing
  runs, inbound trades, review votes, in-season projection behavior — ship
  verified by fixture and reasoning, and are confirmed the first time they
  occur. The living documents say so rather than implying parity with what was
  actually tested.
- Write-path safety — dry-run, pre-write revalidation, response
  classification, verification read, global disable — is unaffected. It is
  runtime behavior required by `NFR-REL-003`, `NFR-REL-004`, and
  `NFR-REL-010`, and it appears in the testing document only because the
  document described it. Reducing verification must not remove it.
- The sanitization rules governing what may be committed are retained in full.
  They are what the secret scanning enforces, and they are the one control
  standing between a capture and a permanent leak in a repository intended for
  publication. ADR 0044 later removed the committed capture itself, and those
  rules now govern the hand-written fixture that replaced it.
- Re-expanding verification later is permitted, but an addition is argued
  against the governing rule rather than against taste. A proposal that cannot
  name a failure which is both silent and expensive does not qualify.
