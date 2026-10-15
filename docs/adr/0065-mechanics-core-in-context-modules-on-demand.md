# ADR 0065: The mechanics core is in every prompt and the modules are read on demand

**Status:** Accepted; settles the mode ADR 0013 deferred; pruning note amended by ADR 0085; evidence-state words amended by ADR 0098  
**Date:** September 6, 2026  
**Relates to:** ADR 0064 (the plugin that carries the core), ADR 0018 (compaction
headroom)

## Context

ADR 0013 authored the handbook full-first and left the runtime mode open, to be
settled from measurements of the whole assembled context rather than from a
token threshold. Full inclusion was preferred and core-plus-detail was the
fallback.

Both were built and measured against the pinned release and route.

| | Resident every turn | On a module read |
| --- | ---: | --- |
| Full handbook | 16,233 tokens | not applicable |
| Core, modules on demand | 5,550 tokens | 1,037 median, into history |

Answer quality is the same. Over ten mechanics questions the core plus its
modules matched full inclusion, the salary-cap nomination question included,
which is the one an agent carrying no handbook answers fluently and wrongly.
Over three ordinary turns it read nothing, so the trigger discriminates rather
than firing on everything. The core alone, without the modules, already answered
four of the five questions that defeated an agent with no handbook, so most of
the value is in the core and the detail is what the remaining fifth needed.

Headroom does not separate them. Compaction fires at 222,000 tokens, so the
fixed context leaves 200,500 against 189,700, a difference of five percent, and
compaction arrives at much the same rate either way.

What separates them is what resident context costs, and that could not be
measured. Language models degrade as context fills; whether 16,233 tokens of
ESPN minutiae dulls the turns with nothing to do with mechanics is the question,
and producing representative scenarios and scoring behaviour across them is
harder and less trustworthy than the decision it would inform. Three ordinary
turns showed no difference, which is close to no evidence.

## Decision

Every turn carries the core: each module's authored `## Core mechanics` section,
titled with its module identifier, assembled when the turn is built.

The modules behind it are installed in the workspace as read-only files, one per
subject, and the agent reads them on demand through the file tool it already
holds, confined to the workspace.

The operating contract carries the trigger, which is what makes the arrangement
work rather than an availability note. It names every module file, requires a
read before the agent states a specific number, threshold, deadline, count or
sequence, and requires it to say so when a read fails rather than answering from
the summary as though it had checked.

The full handbook is the recorded fallback, reachable by returning it from the
same hook. Choosing it is a change to one function and the removal of the
trigger.

Both halves are cut from the canonical modules the same way: frontmatter and
evidence sections come out whole, claim identifiers are removed and the
evidence-state words beside them kept, and each title is labelled with its
module identifier so a cross-reference names a file the agent can open. Whole
spans come out and one label goes on; no sentence is rewritten, which is what
makes the result trustworthy without anyone reading it.

## Consequences

- Resident context falls by 10,683 tokens on every turn, and rises only on turns
  that ask for a specific value.
- **The index is load-bearing and its failure is silent.** The agent cannot list
  a directory, so the names in the contract are its only route. Given a wrong
  name it guessed filenames, missed nine times, and answered from the summary
  without mentioning it had failed, which reads as verified. A test pins the
  contract's list to the installed directory, and another pins that directory to
  the canonical source.
- A mechanics turn costs a round trip and about 1.4 times the tokens of a full
  turn, paid exactly when a specific value is wanted, which includes a draft or
  a deadline.
- A module read into history is summarized by compaction like anything else, and
  the trigger is what repairs that: the next specific claim reads it again.
  Tool-result pruning would trim it harder, and is off for this provider.
- The modules are generated into the versioned workspace rather than assembled
  on the host, so what the deployment installs stays literally what the tree
  holds, which the assembly, its retirement of unshipped files, and the deploy's
  own assertion all depend on.
- Whether resident context was worth reducing is unestablished in both
  directions. What makes this the right way round is that reducing it is
  reversible for one function's worth of work, while the evidence that would
  settle it does not exist and is not cheap to produce.

## Alternatives rejected

- **The complete handbook in every prompt.** It answers as well, needs no index
  and cannot fail silently, and never pays a round trip. It is rejected on the
  one thing neither could measure: 16,233 tokens resident on every turn, against
  a documented tendency of these models to degrade as context fills. This is the
  closest alternative and the one to revisit first.
- **Rewriting the core sections to point at their modules.** Unnecessary. The
  trigger belongs in the contract, where it is one statement rather than fifteen.
- **A mechanics lookup service, search index, or embeddings**, refused by
  ADR 0013 and unchanged here.
- **A directory-listing tool**, so the agent could discover module names instead
  of being given them. That widens the model-visible catalog, which ADR 0020
  makes a decision of its own, to save a list a test can hold.
- **A token threshold** deciding the mode, refused by ADR 0013 and unchanged.
