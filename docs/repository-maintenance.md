# Repository Maintenance

**Status:** Living project-specific recurring-maintenance checklist
**Last updated:** August 1, 2026

## Scope

This file records only recurring maintenance obligations specific to
version-controlled artifacts in this project. It is intentionally short.

It does not restate ordinary development practices, dependency hygiene,
backup operations, deployment administration, or personal installation and
memory review. Detailed steps belong in the owning skill or verification
procedure rather than being duplicated here.

## Recurring tasks

### RM-01 — ESPN mechanics preseason audit

- **Trigger:** Once per fantasy season after ESPN exposes the new season's
  product behavior and before the owner's draft; also when a focused
  discrepancy demonstrates that the handbook may be wrong.
- **Procedure:** Run the repository's `update-espn-mechanics` maintainer skill
  in comprehensive mode for the preseason audit or focused mode for a named
  correction.
- **Owned artifacts:** Canonical mechanics modules and manifest, evidence and
  contradiction records, generated full/core handbooks, validation scripts,
  related fixtures/evaluations, and context-plan measurements.
- **Completion evidence:** Human-reviewed update report; schema, stable-ID,
  evidence, link, coverage, generation-consistency, and token checks; fresh
  review when claims materially changed.
- **Approval:** Research does not become authority until the repository change
  is reviewed and approved.

### RM-02 — ESPN API contract audit

- **Trigger:** Once per fantasy season before relying on the new season in
  production, and whenever ESPN behavior, fields, views, writes, response
  shapes, or the first-party client's request profile materially diverge from
  committed contracts.
- **Procedure:** Revalidate only the ESPN fields, views, mappings, projection
  surfaces, legality/lock behavior, and write outcomes upon which released
  capabilities depend. Include ESPN's published projection methodology: whether
  the multi-game figure remains a 17-game projection without injury discount,
  and whether the flat positional games-missed factors ADR 0033 depends on have
  changed. These are dated external claims that can change silently between
  seasons, and the conversion is wrong rather than merely stale if they do.
- **Owned artifacts:** Dated capability/evidence records, written fixtures,
  parsers/models, schemas, contracts, the versioned browser-compatible request
  profile the shared ESPN HTTP adapter sends, and affected
  tests/documentation.
- **Completion evidence:** Current-season captures held locally and recorded as
  dated evidence, a live re-check of the fields released capabilities depend
  on, explicit unsupported/unknown cases, and a review of any mechanics
  handbook implications. ADR 0040 removed
  the contract-test suite that previously carried this, which makes the
  seasonal re-check the primary drift detection rather than a backstop.
- **Approval:** Live probes are read-only by default. Writes follow the
  rollout stages in `docs/testing-strategy.md` §4.

## Adding an entry

Add a recurring task only after the project identifies a concrete artifact
that predictably becomes stale and a project-specific procedure that prevents
meaningful failure. Do not add generic reminders merely because they are good
engineering practice.
