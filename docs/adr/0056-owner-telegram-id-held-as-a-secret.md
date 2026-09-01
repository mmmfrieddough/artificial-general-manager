# ADR 0056: The owner's Telegram id is held as a deployment secret

**Status:** Accepted; amends ADR 0031's store table  
**Date:** September 1, 2026  
**Relates to:** ADR 0031 (manual deployment with externally held values), ADR
0042 (portable OpenClaw configuration)

## Context

ADR 0031 sorted externally held values into three kinds and named a store for
each: provisioning secrets and application secrets in GitHub secrets, non-secret
installation values in GitHub variables. It listed the SSH public keys, the
hostname, and the owner's Telegram user id as the third kind.

That table was written before any value in it had a delivery mechanism. The
Telegram id acquired one when the host was given the file its agent
configuration includes, which is where the id has to arrive: it is the allowlist
that decides whose messages the assistant answers, and pairing cannot supply it
because pairing needs a running Gateway and the Gateway does not start until
that file exists.

The classification the table encodes is about what a value grants. On that test
the id is correctly placed. It is not a credential, and holding it does not let
anyone reach the assistant, which answers that id alone and keeps its bot token
separately.

What the table did not weigh is publication. This repository is intended to be
published, and a public repository's workflow logs are public with it. Variables
are not masked, so anything that prints one carries the id into a log that
outlives the run: a task's arguments, a diff enabled while debugging, a line
echoed to see what a step received. Each of those is a change someone makes for
an unrelated reason.

## Decision

**The owner's Telegram id is held as a secret rather than a variable.** The rule
the store table encodes becomes: secrets hold what grants access and what
identifies the owner; variables hold the rest. The two values that stay
variables, the hostname and the SSH public keys, identify neither.

**The file it lands in on the host is not treated as secret.** It is installed
at the same mode as the agent configuration beside it, which the Gateway opens
as its own unprivileged user and which is no more secret for holding half the
same values. A narrower mode is available and buys nothing: the host carries one
unprivileged account and it is the Gateway's. The classification decided here is
about the deployment's store and the logs its runs produce, not about the value
at rest on a single-purpose host.

## Alternatives rejected

**Hold it as a variable, as the table says.** Nothing in the deploy prints it
today, so this costs nothing today. It bets that nothing ever will, and the only
thing standing behind that bet is someone noticing a new log line during review.
The value is written once and read on every run, so a secret retires the bet
instead of watching it.

**Keep it out of the deployment and pair on first contact.** This is how the
release expects an owner to arrive and it would hold no identifying value at all.
It cannot work here: pairing answers a first message with the sender's id but
needs the Gateway already running, and this installation holds its configuration
immutable so an approval could not persist into it either.

## Consequences

- Redaction covers a run's log output whatever put the value there, including a
  line added later for another purpose, so the exposure is closed at the store
  rather than at each place that might print.
- The value cannot be read back out of the deployment once set. Recovering it
  means reading the sender back from the Bot API again, which is one request and
  needs no host.
- The task that writes the file suppresses its own logging, as the other
  secret-bearing tasks do, so a failure there reports less than a failure
  elsewhere in the role.
- A weak identifier is now protected as strongly as a credential. That is
  accepted rather than overlooked: the cost is one row in a table, and the
  asymmetry runs the safe way.
