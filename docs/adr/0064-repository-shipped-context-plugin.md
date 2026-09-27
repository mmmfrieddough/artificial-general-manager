# ADR 0064: A repository-shipped plugin carries what has to be in every prompt

**Status:** Accepted; amends ADR 0020  
**Amended by:** ADR 0068, ADR 0072 for the config line the release now
requires before the hook runs at all, and ADR 0080, under which the plugin also
contributes the scheduling tool and keeps the wake  
**Date:** September 6, 2026  
**Relates to:** ADR 0012 (the replaceable current reference), ADR 0013 (the
curated mechanics handbook)

## Context

Two accepted designs need content in a prompt that no file can put there. The
mechanics core has to be present on every run without a retrieval step, and
the current fantasy reference has to sit after completed history, ahead of the
latest trigger, as one snapshot that spans a turn's internal continuations and
never enters the transcript.

Against the pinned release only one mechanism does either. A plugin's
prompt-build hook returns system context that the runtime places at the head of
the system prompt under its own header, bound by no injection cap and holding no
filename, and returns turn context that the runtime prepends inside the current
user message, leaving the transcript the owner's words alone. The same hook
serves both.

The alternative for the mechanics alone is the bundled hook that loads extra
workspace files. It accepts only the release's recognized bootstrap names, so
the core would have to ship under a name a requirement reserves for
something else, under two caps that would both have to be raised past it. It
buys its independence from a plugin by contradicting a requirement, and it does
nothing at all for the current reference.

ADR 0020 makes this a decision rather than an installation detail: it applies
positive selection to plugins as well as tools and skills, and a plugin on the
deployed surface is a capability and context change that has to be reviewed.

## Decision

One repository-shipped plugin is admitted to the deployed surface, and it is the
project's only one. It exists to place repository-controlled content into
prompts that the runtime assembles, and it carries both of the designs above.

It contributes no tool, no command, no skill, and no channel, so it adds nothing
to the model-visible catalog that ADR 0020 keeps minimal. That is the whole
condition of its admission: a later contribution that would put a callable in
front of the model is a new decision, not an extension of this one.

Its content is read from the repository at the moment a turn is built, so a
correction to the source reaches the next turn rather than waiting for a rebuilt
artifact, and nothing generated is committed.

The hook fails open on a time budget: a contribution that throws or overruns
leaves the turn running without it, with one log line as the record. That is not
acceptable on its own for content the product depends on, so the deploy asserts
that the block is in the assembled context, and a size below what the source
holds fails the deploy.

## Consequences

- The deployed surface carries a plugin. Its files are part of the repository
  copy the deploy installs, and the configuration names its path as an
  installation value, beside the workspace path, because it differs between a
  checkout and the host.
- The plugin's own manifest decides whether the Gateway starts its hooks at all,
  and a manifest that fails to declare the capability leaves every delivered
  turn without the block while a local run still carries it. That failure is
  invisible to the deploy's probe, which runs locally, so it is held by a check
  on the manifest instead.
- Content contributed this way is outside every bootstrap cap, so it does not
  compete with policy and memory for the injection budget. It still counts
  against the route's context budget.
- The current reference inherits this record rather than making the case again.
- Narrowing the agent's file reads below the workspace, where the mechanics
  modules it reads on demand sit, would need a second hook on this same plugin.
  Nothing else in this release does it.

## Alternatives rejected

- **The bundled extra-files hook**, for the reasons above. Its one advantage is
  that a file read from disk announces a miss and a truncation in the prompt
  where the hook route is silent, and the deploy's assertion recovers that.
- **Placing the mechanics in the operating contract**, which both the product
  requirements and the architecture refuse, and which the caps would truncate.
- **A mechanics lookup service, a search index, or embeddings**, refused by
  ADR 0013 and unchanged here.
- **A context-engine plugin**, which would put the reference in a message of its
  own at the price of owning assembly and compaction for every run.
- **Patching the release.** No supported mechanism was missing.
