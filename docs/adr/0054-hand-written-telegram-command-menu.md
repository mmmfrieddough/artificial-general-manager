# ADR 0054: The Telegram command menu is written by hand

**Status:** Accepted; narrows `FR-SKILL-014`, rewrites `FR-CONV-004`,
`docs/architecture.md` §7.2's interaction surface, `docs/product-spec.md` §8.1
item 21, and the Telegram bullet in [docs/roadmap.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/roadmap.md) §2; partially resolves
`OQ-TELEGRAM-03`; amended by [ADR 0102](0102-espn-cookies-outside-the-transcript.md)  
**Date:** August 29, 2026  
**Relates to:** ADR 0020 (minimal model-visible capability surface), ADR 0032
(Telegram delivery and turn discipline), ADR 0042 (portable OpenClaw
configuration)

## Context

Left at its defaults the release fills the Telegram command menu with its own
harness. Measured against the pinned release, forty-four built-in commands
register alongside the two skills, before the dock and plugin commands a running
bot also carries: session control, model selection, exec defaults, queue
behavior, reasoning visibility, elevated mode, trace output. None of it belongs
to a fantasy assistant, and an owner opening the menu meets it before anything
the product does.

There is no way to remove them one at a time. Five of them answer to a flag, and
those five are opt-in and already absent; every other built-in registers
unconditionally. Whatever is decided here is decided for the whole set.

The skill entries are no better, for a different reason. A skill's menu
description is its `description` frontmatter taken verbatim, and that string is
routing text addressed to the model: it says when to run and what the procedure
produces, at a length the menu truncates. The release offers no second field for
the owner, so one string serves two readers and suits neither.

`FR-CONV-004` and `FR-SKILL-014` both assumed the release's native registration
was the mechanism, and `FR-SKILL-014` went further, requiring that a skill be
kept out of the menu through the supported per-skill setting. `OQ-TELEGRAM-03`
anticipated the question and named accepting whatever registers as the fallback
if suppression proved impossible.

## Decision

**Native command registration is off for Telegram, and the menu is written by
hand in `channels.telegram.customCommands`.**

Custom commands are the one menu source the native switch does not gate, which
is what leaves a menu to write at all. They carry a name and a description and
nothing else, so tapping one sends that text as an ordinary message, and a name
matching a packaged user-invocable skill dispatches into it through the text
path.

**Every entry names such a skill, and the menu is the whole of what the owner is
offered.** An entry naming anything else would arrive at the model as bare text
with no procedure behind it, which is a command in appearance only.

Descriptions are written for the owner. Skill frontmatter goes back to being
routing text with one audience.

**Hiding is not disabling, and this record says so rather than leaving it to be
discovered.** Built-in commands still run when typed. The directives `/fast`,
`/model`, `/exec`, `/queue`, `/think`, `/verbose`, `/trace`, `/reasoning`, and
`/elevated` are parsed ahead of the command handlers on every message from an
authorized sender and cannot be turned off at all, because the release's command
schema carries no entry for them. What the menu decides is what the owner is
offered, never what the surface accepts. ADR 0020's control is the absence of a
tool from the model's catalog; this is a different surface and does not inherit
that guarantee.

## Alternatives rejected

**Accept whatever registers**, which is what `OQ-TELEGRAM-03` named as the safe
fallback. It costs nothing to implement and leaves the owner's only interface
opening onto fifty entries of someone else's harness, with the two that matter
at the bottom carrying text written for the model. The fallback was written
before it was known that anything better was reachable.

**Turn text command handling off as well**, which would stop the built-ins
running when typed and is the only thing that comes close to disabling them. It
is gated on the same flag as skill dispatch, so it takes deterministic skill
invocation with it: every menu entry would become a prompt for the model to
interpret. That trades a real capability for a partial answer to a discovery
problem, and it still leaves the directives untouched.

**Rewrite skill descriptions to serve both readers.** This needs no
configuration change and fixes the smaller half of the problem. It leaves the
built-ins in place, and it makes the model's routing text answer to a second
audience, which is how routing text stops being good at routing.

## Consequences

- `FR-SKILL-014` narrows. `user-invocable` still decides what the owner is
  offered, but suppression is absence from a hand-written list rather than the
  release's per-skill setting, and the requirement's prohibition on relying on
  an unregistrable name is now moot.
- `FR-CONV-005`'s status, model, stop, and queue controls leave the menu while
  staying available to a typed command. The requirement is unchanged; what the
  owner is shown is not.
- The menu and the skill list are two places that must agree, which is an
  obligation nothing would otherwise enforce, so the test suite carries it. A
  user-invocable skill without its entry is unreachable, and an entry naming
  anything else fails the same assertion.
- Each new user-invocable skill arrives with menu copy written for the owner.
  That is a small standing cost paid once per skill, and it is the point rather
  than a side effect.
- The registration lives on Telegram's servers and is deleted and rewritten
  whenever the computed list changes, so the first start after this lands
  replaces whatever the bot currently advertises.
