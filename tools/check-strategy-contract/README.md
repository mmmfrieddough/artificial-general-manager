# Strategy contract check

Fails when the strategy that reaches every prompt stops covering the canonical
`STR-EDGE-*`, `STR-PRIN-*`, and `STR-POL-*` contract in `docs/strategy-spec.md`.

```bash
python3 check.py [<specification> <rendering>]
```

Python standard library only, and it anchors its own path, so it runs from any
directory. Exit status 1 lists what is not carried; exit status 2 means it could
not find one of the two files, or found no canonical sections at all, and is
reporting nothing rather than coverage.

## Why it guards anything

`docs/strategy-spec.md` §9 maps those three families to persistent strategy
context, and `docs/context-plan.md` requires them complete and without a
retrieval step, which is what `knowledge/strategy.md` delivers through the
plugin.

Losing one of them is silent in both directions. The agent complies fully with
the strategy it was given, so nothing it says looks wrong: a rendering that
dropped the market-signal boundary produces an agent that reads a large recent
surprise as a claim about the player, states it confidently, and is exactly as
fluent as one that did not. The specification meanwhile still describes a rule,
and reads as though it were in force.

ADR 0040 removed a coverage check over the whole specification and requires a
later one to name a failure that is both silent and expensive. ADR 0068 carries
that argument for this.

## What it compares

Section titles, because they are the only join available. The rendering carries
no identifiers, since the deployed agent has no path to this repository and an
id it cannot resolve spends tokens and lends unearned authority, which
`check-doc-references` enforces. So the `STR-PRIN-03` entry, titled `Use ESPN as
the sole numerical performance forecast`, is expected as a `###` of that title
in the rendering. Depth counts because a subsection standing on its own reads as
a rule of the same standing as the one it qualifies.

Coverage runs one way, as the parity check next door does. A rendering carrying
a section the specification does not is the code moving ahead of a frozen
document, which is what the freeze exists to allow, so it passes. The sections
the rendering carries and the specification does not are still listed when
something is missing, because a retitled section is a miss and an addition, and
the pair is what says so.

Subsections come with their entry, under the subtree rule §9 states, because
several of them carry material that exists nowhere else: the surprise block's
market-signal boundary and the admissibility of headlines are both subsections
of `STR-EDGE-04`. Subsections under an entry outside the three families are not
collected, since their parent is not mapped here.

The rendering's own grouping headings are `##` and are not compared.

## What it does not cover

**What a section says.** A title present over a paragraph that lost the rule
under it passes here. Nothing mechanical distinguishes a faithful rendering from
a hollowed one, and the reviewer is what reads for that.

**Whether the strategy reaches a turn.** The plugin assembles it, and a
contribution dropped from that assembly leaves this check reporting coverage of
a file no prompt carries. `tests/test_strategy_context.py` holds that instead.

**The rest of the specification.** `STR-PROC-COMMON`, `STR-WF-*`, and
`STR-SKILL-*` belong to skills rather than to persistent context, and this
check ignores them.
