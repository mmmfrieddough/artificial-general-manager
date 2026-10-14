# ADR 0073: The documents are living again, and the identifier system is retired

**Status:** Accepted; supersedes ADR 0060 (frozen specifications); amended by ADR 0095
**Date:** September 20, 2026

## Context

ADR 0060 froze the product specification, architecture, strategy specification,
roadmap, context plan, and open questions. It ended a real cost: one decision
had been a change to seven files, and the merges showed it.

The freeze traded that for a worse failure. A frozen document keeps its
authority and loses its accuracy, and the routing table still opened it first,
so agents read design intent as current behaviour and were misled by it.
Architecture section 4.3 lists a `maintenance-skills/` directory and a
`SECURITY.md`, neither of which exists, and calls `README.md` a document map it
stopped being. That section is what the `area:` labels cite for their own
definition.

The freeze also misread its own evidence. What made a decision expensive was the
identifier graph: 326 requirement ids, a decision index recording every id and
section a record rewrote, and a rule that implementing part of a specification
must not leave it describing the behaviour as planned. One index row named
fifteen such items. Editing a few lines of plain prose was never the expensive
part, and it is not worth a freeze to avoid.

## Decision

**The documents are living again.** The product specification, architecture, and
context plan are edited when something they describe changes. Tense carries what
is built and what is planned, so a document converges on describing the system as
the work lands, with no status labels and no separate planning artifact.

**The identifier system is retired.** Requirement ids are removed from those
three documents. Nothing replaces them: sections have titles, and prose refers to
things by name. Existing records under `docs/adr/` keep the ids they cite,
because a decision record states what was true when it was written and is not
edited afterwards.

**The obligation is capped at the sentence.** A change fixes prose it made
untrue. It does not audit the document, hunt for affected references, or add
detail for completeness. Drift is expected and is not a defect to file. The cap
is the decision: an uncapped instruction to keep documents correct reproduces the
churn this record is removing.

**The roadmap and the open questions are deleted.** GitHub milestones own
delivery order and issues own unresolved choices, so both documents were second
copies.

**A decision record ships with the change it justifies.** The `type: decision`
issue type is removed, because work is either investigation, which is research,
or building, which is a task. Records state what was decided and why, and name
rejected alternatives only where something real was rejected.

The strategy specification is out of scope and keeps its identifiers, which the
strategy contract check still reads.

## Consequences

- The documents will be wrong in places, because the cap permits it. That is
  cheaper than the freeze, where every document was wrong by construction and
  said so in a status line readers discounted.
- Decision records now cite identifiers that no living document defines. They
  resolve against this repository's history, which is where a dated record
  belongs.
- Nothing measures whether the documents stayed useful. The previous answer to
  that was a reconciliation obligation, and it cost more than it returned.

## Alternatives rejected

**Keep the freeze and demote the documents out of the routing table.** Cheap, and
it stops the misleading. Rejected because it answers the question of where
current behaviour is written with nothing, leaving the code as the only source
and every agent to rediscover intent.

**Split planning documents from current-state documents.** This is what the
tooling built for coding agents does, and the discipline that makes it work is
that a proposal is temporary and archives on landing. Rejected because the issue
tracker already holds proposals, and a second place to put them is the
duplication this record is trying to end.

**Repartition the documents by area so a change touches one file.** Rejected as
solving a cost that was not being paid. Editing a few lines in several documents
is acceptable when the edits are prose.
