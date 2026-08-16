# ESPN Mechanics Handbook — canonical source

**Status:** First-generation authored draft. **Not reviewed, and therefore not
authority.** Nothing here may be promoted into the runtime context path until a
separate review session accepts it (`docs/espn-mechanics-authoring-brief.md`
§10).
**Last updated:** August 15, 2026
**Related:** `docs/espn-mechanics-authoring-brief.md`, ADR 0013,
`docs/product-spec.md` §5.4.2, `docs/architecture.md` §3.9,
`docs/research/espn-mechanics-first-generation-session.md`

This tree is the canonical modular source described by `FR-MECH-001`. The
complete handbook and the always-present core are generated from it; they are
not authored here and do not live here.

## What belongs here

Generic ESPN Fantasy Football mechanics: what a setting means, what the
platform enforces, what a commissioner controls, and where ESPN's own
documentation is silent or inconsistent.

What never belongs here, per the brief §4: any league's selected values,
typical or representative values from other leagues, house rules, strategy,
current player or news data, independent projections, or an inferred claim
written as though ESPN documented it.

A module says what a setting *means*. Current ESPN state supplies what a
league has *set* (`FR-REASON-014`).

## Modules

| Module id | File | Domain |
| --- | --- | --- |
| `MECH-FOUND` | `foundations.md` | Fantasy-football foundations, league types, season shape |
| `MECH-GLOS` | `glossary.md` | Terms and on-screen abbreviations |
| `MECH-LSET` | `league-settings.md` | Setting categories, who may change them, when they lock |
| `MECH-SCOR` | `scoring.md` | Scoring formats, categories, and stat semantics |
| `MECH-ROST` | `rosters-and-eligibility.md` | Roster slots, position eligibility, limits |
| `MECH-LINE` | `lineups-and-locks.md` | Lineup changes, lock times, unusual timing |
| `MECH-IRIL` | `injured-reserve.md` | Availability designations and IR/IL slot mechanics |
| `MECH-WAIV` | `waivers-and-free-agency.md` | Acquisition systems, waiver processing, claims, drops |
| `MECH-TRAD` | `trades.md` | Trade lifecycle, review, veto, deadline, limits |
| `MECH-SCHD` | `schedules-standings-and-playoffs.md` | Matchups, standings, tiebreakers, playoffs, byes |
| `MECH-DRFT` | `draft-and-keepers.md` | Draft methods, order, keepers, pick trading |
| `MECH-CORR` | `corrections-and-unusual-games.md` | Stat corrections, suspended games, maintenance windows |
| `MECH-LMGR` | `commissioner-and-platform-controls.md` | League-manager powers and the ESPN/LM boundary |
| `MECH-COND` | `conduct-and-enforcement.md` | ESPN conduct guidance and enforcement boundaries |
| `MECH-PROJ` | `projections.md` | What each ESPN projection surface represents |

`manifest.yaml` is the machine-readable form of this inventory and carries the
build contract. `evidence/` holds the source records, the recorded
contradictions, and the observations.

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
section that asserts it, `## Core mechanics` included. The core is extracted
into the always-present artifact on its own, so a qualification left further
down the module does not reach a reader in core mode.

Claim ids are `<MODULE-CODE>-C<nn>`, numbered within a module and never reused
after retirement. Each module's `Evidence and unknowns` section carries the
authoritative table: claim id, evidence state, source ids, and note. Source ids
resolve in `evidence/sources.yaml`.

An `inferred` claim is one this session concluded from documented text without
ESPN saying it. It is not a licence to fill a gap: where ESPN is silent and
nothing supports an inference, the claim is `unresolved` and says so.

## Build contract

Consumed by the deterministic build (issue #80) and its validation (issue #81):

- Each module is Markdown with a YAML frontmatter block carrying `id`, `title`,
  `topics`, `applicability`, `season`, `last_verified`, and `evidence`.
- `evidence` is **derived, not curated**: the sorted set of every source id
  cited by that module's claim table. It is regenerated rather than edited, so
  a source-change sweep driven by it cannot miss a dependency.
- The always-present core is the content of each module's `## Core mechanics`
  section, extracted verbatim from that heading to the next `##`. It is an
  authored extraction, not a generated summary (`FR-MECH-002`).
- Module order for concatenation is `manifest.yaml`'s `modules` sequence.
- Generated artifacts belong in `openclaw/workspace/mechanics/`, never here.
