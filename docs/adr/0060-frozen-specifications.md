# ADR 0060: The specifications are frozen and the queue carries the obligations they held

**Status:** Superseded by [ADR 0073](0073-living-documents-without-identifiers.md)
**Date:** September 6, 2026
**Relates to:** ADR 0040 (verification scoped to silent failures), ADR 0044
(hand-written fixtures)

## Context

The documents under `docs/` were written ahead of the code and declared durable
sources of truth, and `CONTRIBUTING.md` required every change to move them in
both directions: implementing part of a specification must not leave it
describing the behaviour as planned. That is a standing reconciliation
obligation over roughly 17,000 lines of design, most of which describes
capabilities that do not exist yet. Of 326 requirement ids, 94 have ever been
named in a commit message.

The obligation was visible in the merges. Across the last 40, fifteen touched
three or more markdown documents and nine changed nothing but documents. The
heaviest were decision changes, because the decision index had grown a second
obligation: its Status column recorded every requirement id, document section,
and sibling record a decision rewrote, so one decision became a change to
seven files. One row named fifteen such items.

Two further mechanisms produced the same effect. [docs/open-questions.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/open-questions.md) held
67 question ids while the issue tracker held fourteen open decision and
research issues doing the same job, and it carried its own resolution
procedure. A repository-maintenance checklist held two seasonal audits with
nothing behind them, which is the failure this project's own guidance names:
nothing schedules a reminder and the first missed round is silent.

The reconciliation was also never the part that helped. What agents demonstrably
read is the routing, the traps, and the reasoning in a decision record. What
they spent changes on was re-tensing prose about work that had just landed, in
documents the owner does not read back.

## Decision

**The product specification, architecture, strategy specification, roadmap,
context plan, and open questions are frozen.** They keep their content and lose
their upkeep. They are not edited when something they describe is built,
changed, or dropped. Where one conflicts with the code or the deployed
workspace, the code wins; where one conflicts with a later decision record, the
record wins.

**A change writes two things into `docs/` and nothing else.** A decision is a
record under `docs/adr/`. An observation of a system this project does not
control is a dated record under `docs/research/`, produced by a research issue
rather than required of every change that touches an external surface. A wire
fact learned while implementing is appended to the document that owns it, which
fires on discovering something rather than on touching something. The
testing strategy and the conduct policy are outside the freeze, because they
state rules that are still applied rather than design that was planned.

**A decision record states its decision and points at what it supersedes.**
The Status column carries `Accepted`, `Proposed`, or the record that superseded
it, and the superseded record gains the pointer back, because a reader who
lands there has no other way to learn it lost. Which requirements and sections
a decision rewrote is no longer recorded: the specifications are frozen, so
there is nothing to keep in step, and the record itself is the current
statement.

**An unresolved choice is an issue.** So is a recurring audit, carrying the
label that gates it, so that it surfaces when work is chosen instead of waiting
to be remembered.

## Alternatives rejected

**Delete the specifications.** They are 17,000 lines nobody reconciles, and
deleting them would end the question. Rejected because agents do read them, and
because the reasoning behind a constraint is often recoverable only there. It is
also unmeasured whether an agent reading the specification produces better work
than one reading the issue and the code; freezing keeps that open at no upkeep,
and deleting forecloses it.

**Keep reconciling, but only the sections a change touches.** This is the rule
as it was already meant to be read, and it produced the churn measured above. A
rule that depends on each session judging what counts as touched will be read
broadly by a session that has just written the code and wants to be thorough.

**Require a research note from every change touching an external surface.**
Kept as a research issue's output rather than a per-change obligation. Notes
produced to satisfy a rule record what the change already knew; notes produced
by an issue exist because someone wanted the answer.

**Write the freeze into `AGENTS.md` alone.** The guidance file states the rule,
but a rule with no record of why is re-litigated by the next session that finds
a stale specification and assumes it should be repaired.

## Consequences

- `NFR-MNT-008` requires a lightweight repository-maintenance document, and it
  is deleted. `NFR-MNT-009` requires a living context plan, and the context plan
  is frozen. Both requirements are left as they stand, which is what the freeze
  means: a specification is not corrected because reality departed from it.
  These are the first two worked examples.
- `RM-01` and `RM-02` no longer have an owning file. They survive as
  `revalidate` values in the mechanics evidence records and as the subjects of
  issues #351 and #352, whose bodies say so.
- The specifications will drift from the code, and that drift is expected rather
  than a defect to file. Their status lines say so, which is what makes them
  safe to leave.
- Nothing detects a specification that has become badly misleading. The freeze
  accepts that: the alternative is the reconciliation obligation this record
  removes.
