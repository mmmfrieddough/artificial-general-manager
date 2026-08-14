# Agent Guide

## Commands

```console agent-commands
npm --prefix tools/espn-draft-harness install
npm --prefix tools/espn-draft-harness run verify
```

`verify` is 22 fidelity checks asserting the simulator still matches observed
ESPN behaviour, each citing a section of `docs/research/espn-draft-api.md`. It is
the only executable check in the repository.

The other tools are invoked directly and anchor their paths to the script, so
they run from any directory. `python3 tools/draft-board/build.py --help` and
`python3 tools/nfl-availability/derive.py --help` list the flags; each tool's
README carries a worked invocation. `derive.py` downloads twelve seasons from
nflverse on first run. `node tools/espn-draft-harness/src/sim.js` starts the
draft simulator, which needs no credentials and makes no network calls.

## Where to look

| Open when | File |
| --- | --- |
| the change touches a product requirement — anything with an `FR-` or `NFR-` id | `docs/product-spec.md` (1920 lines; find by id, don't read whole) |
| the change touches system structure, components, or constraints | `docs/architecture.md` (1961 lines; find by section) |
| the change touches verification, release gates, or live-write rollout | `docs/testing-strategy.md` (1212 lines) |
| the change touches fantasy strategy or procedure — anything with a `STR-` id | `docs/strategy-spec.md` (1882 lines; find by id) |
| you hit something undecided, or need the current assumption for an `OQ-` id | `docs/open-questions.md` |
| you need the rationale for an existing decision | `docs/adr/README.md` — the index; read the Status column before citing any ADR |
| you are touching ESPN draft protocol, wire formats, or `draftStrategy` | `docs/research/espn-draft-api.md` (1798 lines; evidence only, see Traps) |
| you need delivery order or what is in the first vertical slice | `docs/roadmap.md`, and `docs/documentation-migration.md` §5 for the slice boundary |
| a seasonal audit may be due | `docs/repository-maintenance.md` |

## Traps

- **ADRs supersede one another.** Six of the thirty-seven are superseded —
  0003, 0005, 0007, 0009, 0010, 0021 — and several others carry "amended by"
  qualifiers. Check the Status column in `docs/adr/README.md` before citing an
  ADR; citing a superseded one is worse than citing none.

- **`docs/original-design.md` and `docs/design-audit.md` are historical.** The
  original is titled "Agreed design and implementation handoff" and is 1794
  lines, so it reads as authoritative and is not. Where it conflicts with the
  durable documents or a later ADR, the durable documents win
  (`docs/documentation-migration.md` §1).

- **`docs/research/` authorizes no feature.** `espn-draft-api.md` and
  `draft-strategy.md` say so in their own status lines — "Not a specification,
  and it authorizes no feature" — and the rest are dated evidence to be
  revalidated against the pinned release. They record what was observed, not
  what may be built. `docs/design-expansion.md` and
  `docs/design-context-candidates.md` are likewise marked non-authoritative.

- **ESPN D/ST player ids are negative.** `-1` is the unfilled-slot sentinel, so
  the correct filled-pick test is `playerId !== -1`, never `playerId > 0`. That
  filter once deleted every defence and produced a phantom "REST omits D/ST"
  finding that survived four runs — see `docs/research/espn-draft-api.md` §4.3,
  which also carries the methodology lesson: a measurement repeated through the
  same code is one observation, not a replication.

- **Draft socket frames must end with `\n`.** An unterminated frame is silently
  discarded on a socket that still looks healthy — no error, no close. `PING`
  answered with `PONG` is the only proof the write path works.

- **`PROVEN` in `tools/espn-draft-harness/src/mockserver.js` is observed ESPN
  behaviour.** Changing an entry means you have new evidence. `HYPOTHESES` is
  what is not established; those defaults are guesses and `--hyp` flips them.

- **`captures/`, `artifacts/`, and `profile*/` are gitignored** because they
  contain league and account identifiers. Do not commit them, and do not paste
  their contents into documents.

- **The QB tier availability factor is preseason-only.** In-season rest-of-season
  projections may already encode role, which would double-count it — `OQ-DRAFT-B`
  is open on exactly this.

- **There is no application source yet.** `tools/` is standalone research
  tooling, not the product. `docs/proposals/repository-scaffolding.md` is
  "Proposed — not yet applied", so the package layout it describes does not
  exist; do not treat it as the current structure or grow product code inside
  `tools/`.

## Working here

- **Requirement ids have one owning file.** `FR-`/`NFR-` in
  `docs/product-spec.md`, `STR-` in `docs/strategy-spec.md`, `OQ-` in
  `docs/open-questions.md`, `RM-` in `docs/repository-maintenance.md`. Cite the
  id rather than copying the text.

- **Unresolved choices are not ADRs.** They stay in `docs/open-questions.md`
  until decided, classified by blocking scope (blocks implementation / blocks
  later feature / nonblocking).

- **Significant decisions go through `docs/proposals/`.** An applied proposal
  records its status date and an "Applied to" list naming every file it changed;
  see `docs/proposals/draft-support.md`. Adding an ADR means adding its row to
  the table in `docs/adr/README.md`.

- **ADRs record decisions and rationale, not implementation detail** — no
  filenames, table names, or helper libraries (`docs/adr/README.md`).

- **There is no CI.** Verification is whatever you run locally, which is the
  fidelity suite above.
