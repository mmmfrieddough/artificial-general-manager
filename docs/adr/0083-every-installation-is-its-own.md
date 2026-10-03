# ADR 0083: The repository develops the agent, and every installation is its own

**Status:** Accepted; amends ADR 0052, withdrawing its ranking of a deployed
host as the real installation and of a local run as a way to run it  
**Date:** October 2, 2026

## Context

ADR 0052 removed a support status from the local run and kept a ranking: the
deployed host is the real installation, and a local run is a smaller way to run
it. The living documents restated the ranking and built on it. They described a
local run as a lesser copy of one installation, competing with it for a
Telegram bot and an ESPN account, and the testing strategy said the project is
one deployed installation and that only it reads the user's league.

Agents read that as a prohibition. More than once an agent declined to exercise
its own throwaway test bot because it would supposedly take messages from the
deployed one, which it could not do: the development bot was never that bot.
The testing strategy taught the same caution about the test league, asking for
approval before a first write, for read-only verification, and for staged
rollout, and holding some leagues back as records. All of it protected things
that hold no value.

## Decision

**This repository develops an agent that anyone can install, and every
installation is its own.** An installation answers one person, its owner, in
one ESPN league, over its own Telegram bot. "The owner" always means the owner
of a particular installation. Development has no owner, and no document uses
the word for anyone working on the project. A document states a decision
rather than attributing it to whoever made it.

An installation comes up on a dedicated host through the deploy workflow,
installed to a prefix of its own on a machine, or as the development
installation run from a checkout. None of them is the project's and none ranks
above another. An installation someone developing the agent happens to run is
one of them, and this repository does not treat it as anything else.

**The development installation is configured only from test credentials,** and
everything they reach is throwaway: the test bot, the test accounts, the test
league, and the state. Development exercises any of it freely, including writes
and league settings, with nothing to confirm beforehand, restore afterwards, or
report. It has no means of reaching a real league or a real bot, and a real
credential found in its configuration is a setup defect rather than a hazard to
work around.

The checkout only ever runs the development installation, and installing a
real one happens outside it. The development installation and a real one share
no directory and no credential except the Codex login, which is shared because
ordinary `codex` use is what keeps it refreshed.

The project owes nothing to anyone's installation. Verification stays
proportionate because the worst outcome is a bad fantasy lineup, with nobody on
call and no money or safety at stake, not because one person uses it.

## Consequences

- The documents that ranked installations or framed development as a hazard to
  one are rewritten: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`,
  `docs/architecture.md` §9.5, `docs/product-spec.md`, and
  `docs/testing-strategy.md`, whose staged write rollout, first-write approval,
  and protected leagues are removed rather than relocated.
- A local installation is installed to a prefix outside the checkout, and one
  launcher runs it and the development installation alike: the Gateway and the
  events service in the foreground, with everything the installation keeps
  under its prefix.
- The development installation binds the test league from the test credentials
  when it starts, with ESPN writes enabled, and its prefix is the checkout's
  `.run/`. A real installation's write mode stays its own setting.
- The sentences that used "the owner" for someone working on the project, or for
  one particular installation, are rewritten to state what they meant.
- ADR 0052 keeps its text as history and gains a pointer here.

## Alternatives rejected

- **Keeping the ranking and adding a line that permits testing.** The
  permission would sit beside the warnings it overrides and lose to them, which
  is how the earlier correction in ADR 0052 was undone.
