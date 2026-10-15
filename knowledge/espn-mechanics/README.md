# ESPN Mechanics Handbook — canonical source

**Status:** Reviewed and accepted on September 6, 2026 by a session that did
not author it, which re-read every claim against the live text of every source
it cites and corrected eight.
`docs/research/espn-mechanics-acceptance-review.md` carries what was checked,
what changed, and what the review could not establish.
Each module's core section reaches the agent's context on every turn, and the
module behind it is installed in the workspace for it to read; the build
contract below says how each half is cut.
**Related:** `docs/espn-mechanics-authoring-brief.md`, ADR 0013, ADR 0065,
`docs/product-spec.md` §5.4.2, `docs/architecture.md` §3.9,
`docs/research/espn-mechanics-first-generation-session.md`

This tree is the canonical modular source described by `FR-MECH-001`, and it is
the only copy. Nothing is generated from it into the repository.

## What belongs here

Generic ESPN Fantasy Football mechanics: what a setting means, what the
platform enforces, what a commissioner controls, and where ESPN's own
documentation is silent or inconsistent.

What never belongs here is enumerated in `docs/espn-mechanics-authoring-brief.md`
§4 — read it there rather than from a summary. Its two most easily forgotten
entries: a league's *typical* values are excluded along with its actual ones,
and an inference may never be written as though ESPN documented it.

A module says what a setting *means*. Current ESPN state supplies what a
league has *set* (`FR-REASON-014`).

## Layout

`manifest.yaml` is the module inventory and the build contract: it lists every
module, its id, its file, and the order they concatenate in.

`evidence/` holds the source records, the recorded contradictions, the
observations, and `corpus.yaml` — the disposition of every article in ESPN's
Fantasy Football category, so that coverage of the corpus is a check rather
than a claim.

## Claim and evidence conventions

Every material claim carries a stable id in prose:

- `[WAIV-C03]` — the claim is **documented**: ESPN states it in a cited source.
- `[WAIV-C03 · observed]`, `· inferred`, `· contradictory`, `· unresolved` —
  any other evidence state, named in the text where a reader meets the claim.

The five state names are `FR-REASON-015`'s own, spelled as that requirement
spells them. `documented` is the unmarked default because it is the common
case; every departure from it is visible at the point of use, which is the
property that requirement exists to protect.

A claim whose state is not `documented` must carry its marker in **every**
section that asserts it, `## Core mechanics` included. A reader who acts on the
core alone never meets a qualification left further down the module.

Claim ids are `<MODULE-ID minus `MECH-`>-C<nn>`, numbered within a module and
never reused after retirement. Each module's `Evidence and unknowns` section
carries the authoritative table: claim id, evidence state, source ids, and note.
Source ids resolve in `evidence/sources.yaml`.

**A fact needed by two modules is stated in both**, each under its own claim id.
That is deliberate: ADR 0013 plans for detail modules to be read one file at a
time, so a module that defers its rule to another is unusable alone. The cost is
that a correction must touch every copy — so when one module's statement is
narrower than another's, the narrower one is a defect rather than a summary.

An `inferred` claim is one this session concluded from documented text without
ESPN saying it. It is not a licence to fill a gap: where ESPN is silent and
nothing supports an inference, the claim is `unresolved` and says so.

## Build contract

`openclaw/plugin/` is what consumes this, and it cuts two halves from the same
source. Every turn carries each module's `## Core mechanics` section, assembled
when the turn is built. Behind it, the whole of each module is installed in the
agent's workspace as a file it reads on demand, written by `just mechanics` and
committed under `openclaw/workspace/mechanics/`.

Both halves lose the frontmatter, the `## Evidence and unknowns` section and
every claim marker, its evidence-state word included, and gain the module id on
the title so a `MECH-` cross-reference resolves to a file the agent can open.
Four things follow for an author: a shipped sentence may never defer to a claim
id, since the id will not be there; anything a shipped sentence relies on may
not live only in the evidence section; a fact the agent must not get wrong
belongs in the core, because the rest is only read when the agent knows to ask;
and a shipped sentence states the rule the way ESPN would publish it, never how
it was established. Who observed it, what ESPN's articles disagree on, and what
no source says belong in the evidence section (ADR 0097).

- Each module is Markdown with a YAML frontmatter block carrying `id`, `title`,
  `topics`, `applicability`, `season`, `last_verified`, and `evidence`.
- `evidence` is **derived, not curated**: the sorted set of every source id
  cited by that module's claim table. It is regenerated rather than edited, so
  a source-change sweep driven by it cannot miss a dependency.
- `## Core mechanics` is what reaches every prompt, so what goes in it decides
  what the agent knows without being asked.

  What goes in it: the rules an agent would be **wrong** without, not the rules
  it would merely be **slower** without. A fact belongs in the core when acting
  without it produces a bad decision rather than a lookup — the four
  acquisition systems, what locks a lineup, which designations block a
  transaction, that a draft reset erases the season to date. A fact belongs
  below the core when it is a value to read, an enumeration to consult, or a
  detail that only matters once a specific case arises: per-slot starter
  maxima, the salary-cap nomination clock, the consolation bracket's placings.

  Two rules follow from the core shipping alone. Anything not `documented` must
  carry its marker here as well as below, so the record of what is not yet
  settled covers every place the rule is stated. And a core section that never names its
  module's subject is a defect — an earlier draft's draft-and-keepers core did
  not mention keepers, so nothing in context would have prompted a read.
- Module order for concatenation is `manifest.yaml`'s `modules` sequence.
- The generated workspace copy is committed and the test suite fails when it is
  stale. Adding or renaming a module means `just mechanics` and a matching name
  in the deployed operating contract, which is the agent's only route to the
  file.
