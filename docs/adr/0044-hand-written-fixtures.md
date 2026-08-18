# ADR 0044: Fixtures are written by hand from a capture that stays local

**Status:** Accepted; amends ADR 0004 and ADR 0040  
**Date:** August 17, 2026

## Context

`docs/testing-strategy.md` §3.1 was written around committed captures: a live
ESPN response, reduced and identifier-remapped until it was safe to store. ADR
0004 describes every write as discovered from real behaviour and captured in
sanitized fixtures, and ADR 0040 retained the sanitization rules in full as the
one control standing between a capture and a permanent leak.

A tool to perform that reduction was scheduled alongside secret scanning.
Building it means writing identifier remapping against a wire shape nobody has
captured yet: there are no fixtures in the tree, no capture to build one
against, and the first real-league read comes a phase later.

## Decision

A capture is made live to learn the wire shape and stays on the machine that
made it, in an ignored path. What gets committed is a fixture written by hand
from the verbatim transcription that goes into `docs/research/`, carrying only
the fields the parser reads. No sanitizer is built.

## Consequences

- `docs/testing-strategy.md` §3.1 carries the rule. Its list of what a
  committed fixture must not contain is unchanged, and now holds by
  construction rather than by a reduction step somebody has to remember.
- A committed fixture carries no residual identifying content rather than
  managed content, which is the stronger claim of the two.
- The fixture documents what the parser expects. A reduced capture documents
  what ESPN happened to send on one day, which is a weaker thing to assert a
  test against.
- The field nobody knew existed is still learned from the local capture, and
  what preserves it is the verbatim transcription under `docs/research/` rather
  than the fixture. A later question about the wire shape is answered there, or
  by capturing again.
- Secret scanning is unchanged and is now the only automated control over what
  a fixture carries. It stays a backstop: nothing about this decision rests on
  it catching a mistake.

## Rationale

The sanitizer was the more mechanical-sounding of the two, which is what made
it look safer. What it actually offers is a managed reduction of content that
had no reason to be in the repository, and a remapping layer written against a
shape that would be discovered after the layer was.

Hand-writing costs the fields the parser does not read, and those are exactly
the fields a test has no view on. The capture still exists while the parser is
being written, which is when its extra fields matter.

## Alternatives rejected

- **Build the sanitizer when the first capture exists.** That is the same tool
  one phase later, against a shape now known. It still ends with a reduced
  response in the repository, which is what this decision declines to have.
- **Commit captures unmodified while the repository is private, and reduce
  them before publication.** Publication timing is the owner's and is not
  scheduled (`OQ-PUBLISH-01`), so this schedules the expensive half at a moment
  nothing announces, over content that accumulates until then.
