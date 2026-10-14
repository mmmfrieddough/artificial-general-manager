# ADR 0068: The common strategy is in every prompt, and the contract keeps the state-refresh rule

**Status:** Accepted; amends ADR 0064; amended by ADR 0095  
**Date:** September 7, 2026  
**Relates to:** ADR 0065 (the same treatment for the mechanics), ADR 0011 (the
projection boundary the strategy carries the reasoning for)

## Context

The common strategy is the synthesis, the principles, and the decision policies:
where the edge is, what a decision optimizes, and how alternatives are compared.
It is required complete, in repository-controlled persistent context, without a
retrieval step. Until now nothing delivered it, so the deployed agent held the
operating contract, the mechanics, and the invoked skill, and nothing that said
what it was trying to achieve.

The release injects a fixed set of bootstrap file names, so a strategy file in
the workspace reaches no prompt on its own. The agent would have to open it,
which is the retrieval step the design refuses, and it would be opened by an
agent that does not know it is missing anything.

Two frozen requirements also both claim one rule. The instruction file must
define state-refresh rules and thin-event handling, and the deployed contract
carries them today. One of the decision policies is the same rule, written
richer: it adds the procedure for a fact that is missing, stale, or disputed,
the treatment of a projection that has not absorbed a known role event, and the
reason freshness reasoning can never harden into a categorical claim. Shipping
the policy whole would put a near-verbatim second copy of the rule in the same
prompt, on every turn, with nothing keeping the two in step.

ADR 0040 removed a strategy-coverage check that resolved every section of the
whole specification to a runtime destination, and requires an addition to name a
failure that is both silent and expensive rather than to argue from taste. The
failure here is narrower and meets that test: a canonical rule dropped from the
rendering leaves an agent complying fully with what remains, so nothing it says
looks wrong, while the specification still reads as though the rule were in
force. What ADR 0040 rejected was a validator over 1,900 lines of prose with no
shipped artifact behind it; this compares one rendering that reaches every
prompt against the eighteen sections it is required to carry.

## Decision

The common strategy is authored as one rendering addressed to the agent, and the
plugin that already carries the mechanics contributes it to every prompt, behind
them: the mechanics are the facts the strategy is applied to, and the strategy
then sits beside the operating contract rather than a slab of reference material
away from it. It is whole: there is no core-and-detail split, because what a
split would push out of the prompt is the rationale, and the rationale is what
stops a rule being misapplied at the edge it was written to govern.

The rendering carries no identifiers, for the reason nothing else the agent
receives does: it has no path to this repository, so an id resolves to nothing
and lends unearned authority. Section titles are therefore the only join back to
the specification, and a check holds the two lists against each other so that a
rule cannot leave the rendering quietly.

The operating contract keeps the state-refresh rule. The strategy defers to it
and carries only what the contract does not: the procedure for a fact that is
missing, stale, or disputed, the authoritative reload before a write and the
verification after it, the projection-staleness case, and the freshness bound.
When to speak about any of it stays with the contract too, where the
notification threshold and loudness already sit.

## Consequences

- State refresh sits where the contract puts it, above the owner's direction and
  their standing directives, rather than below them where strategy sits. A
  directive that narrowed how current state must be before a write is the case
  that separates the two layers, and it is a real one.
- The rendering is the agent's strategy rather than a copy of the specification.
  Reading them side by side is how a divergence in substance is found; the check
  sees titles and cannot see a section hollowed out beneath one.
- Coverage is checked one way only. ADR 0060 froze the specification and put the
  code above it, so a rendering that grows past what that document holds is the
  intended direction of travel and passes. Dropping a canonical rule is what
  fails, and the honest repair is a record saying why, not a weaker check.
- Resident context grows by 17,000 characters on every turn, taking the plugin's
  whole block to 41,424, against a compaction trigger that leaves ample
  headroom. It is smaller than the mechanics beside it and it is the only block
  that says what the agent is for.
- The plugin carries a second contribution and still registers nothing
  model-visible, which is the condition ADR 0064 admitted it under. The deploy
  asserts one size for the whole block, so it needs no second figure.
- The strategy is not a file in the workspace, so nothing there names it and the
  agent has nothing to open. Its standing is stated in the contract's authority
  order, which already named it.

## Alternatives rejected

- **Shipping the policy whole and leaving the contract's copy.** Two copies of
  one rule in one prompt, drifting apart the first time either is edited, and
  the duplication is invisible from inside either file.
- **Deleting the contract's section and letting strategy own the rule
  outright.** It is the richer statement, but the instruction file is required
  to define state refresh, and the move would drop the rule below owner
  direction and directive memory.
- **A workspace file the agent reads when it needs strategy.** The material is
  needed on turns that do not know they need it, which is what makes a retrieval
  step the wrong shape here rather than merely a slower one.
- **Checking both directions, or checking order.** It would make a frozen
  document the authority over the artifact that ships, so the next strategy
  improvement would fail with no legal repair but weakening the check, which is
  how a check gets deleted.
- **A core-and-detail split, as the mechanics have.** The mechanics split works
  because a specific number is a thing the agent knows it is about to state. A
  strategic boundary is not: it is misapplied confidently, and by the time a
  detail read would be triggered the reasoning has already gone wrong.
