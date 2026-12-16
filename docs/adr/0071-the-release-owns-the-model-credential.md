# ADR 0071: The release owns the model credential, seeded once by the deploy

**Status:** Accepted; holds ADR 0031's single-action deploy intact, which is
what rules out the alternative below; how the seed is adopted, and how a stored
credential is replaced, amended by ADR 0072; how the seed is delivered and
adopted, amended again by ADR 0133
**Date:** September 15, 2026
**Evidence:** measured against the pinned release on the deployed host after the
model route failed in service

## Context

The deployed assistant stopped answering, and reported a provider authentication
failure to the owner. It had been up for ten days.

**The credential was not expired in the way that phrase suggests.** The gateway
log carries `ProviderAuthError: No API key found for provider "openai"`, not a
refusal from the provider and not a failed refresh. The last successful call to
the model endpoint was at 15:35 UTC and the first failure at 19:22 UTC, and the
access token in the delivered file expired at 17:52 UTC, between the two. The
release's auth store held zero rows throughout, so nothing had ever been
persisted or renewed there.

**Nothing on the host was renewing anything, and nothing was going to.** The
release treats the Codex CLI's `auth.json` as a foreign store: it reads that file
and never writes it back, and it admits the credential into its own auth store
only while the access token inside is still valid. The refresh machinery operates
on stored profiles, so a credential that is refused admission is never a
candidate for renewal. The window in which a stored credential would be refreshed
is exactly the window in which a delivered file is dropped instead, which is why
the failure reads as a missing credential rather than as an expired one.

This is invisible on a developer's machine because the Codex CLI is also running
there and rewrites the file on every refresh. The deployment was borrowing a
credential whose renewal lived in a process that was not installed on the host.

The record at `docs/archive/openclaw-subscription-credential-source.md` observed
that the file travels and that the auth store was empty, and left renewal open
on the ground that it needed elapsed time rather than another run. The elapsed
time has now happened, and the answer is that renewal never occurs on this path.

## Decision

**The deploy delivers a seed in the release's own credential format, and the
release owns the credential from then on.** The role writes the token pair from
the secret to the credential file the release imports from. The
first start that finds no auth store copies the pair into that store and saves
it; every later start reads the store and does not open the file again. The
release then refreshes the access token, rotates the refresh token, and writes
both back to the store without help.

The variable that pointed the release at the Codex CLI's home is removed
wherever the deployment set it. There is one credential path on the host, not
two.

**No expiry is carried in the seed.** Absent one the first turn takes the refresh
path, so the access token in the secret is allowed to be stale and only the
refresh token has to work. That also removes any requirement that the captured
secret be recent.

Four things were measured on the host before this was chosen, each as a completed
turn against the model endpoint rather than as a status command, which the
archived record established is not a valid instrument here.

- A seed whose expiry was already an hour old authenticated and completed a turn.
  The same credential on the file path is what had just failed, which is the
  whole difference between a borrowed file and an adopted store.
- The stored refresh token after that turn differed from the seed's, so the
  provider rotates on refresh and the copy in the secret does fall behind.
- The original refresh token still authenticated afterwards from a second state
  directory, taking the store there to a third distinct value. The parent is not
  invalidated by a child's use, so a seed captured once stays usable across
  rebuilds.
- A seed carrying no expiry at all authenticated.

## Consequences

- The deployment stops having a lifetime. It previously lasted exactly as long as
  one access token, about ten days from whenever `codex login` last ran.
- A rebuild needs no human in the loop. This is what ruled out the alternative of
  logging in on the host, which is otherwise the supported path.
- Replacing the credential now means replacing the secret and deleting the auth
  store, since a store that exists is what the release reads. Deleting the
  delivered file achieves nothing, and the deployment's own documentation
  carries the sequence.
- The seed sits unused in the secret until a rebuild needs it, so its health is
  unobservable until that moment. The failure is loud rather than silent: the
  turn at the end of the deploy fails the run red, on a host that is already
  provisioned, and logging in on the host is the recovery.
- A local run is deliberately left on the Codex CLI path, because a developer's
  machine has the CLI that keeps that file current. It fails the same way on a
  machine that has not run `codex` in about ten days, and `README.md` says so.
- The parent refresh token was observed surviving one rotation minutes apart.
  Nothing establishes that it survives weeks, many rotations, or a change of
  policy at the provider.

## Reconsideration triggers

Revisit this decision if:

- the pinned release stops adopting that credential file, which it treats as a
  legacy import path and reads only when no auth store exists;
- a deploy onto a rebuilt host fails its closing turn with a refused refresh
  token, which is the observable form of the parent being invalidated after all;
  or
- the provider stops issuing refresh tokens that outlive a single exchange, at
  which point nothing capturable in a secret can seed a rebuild and the login on
  the host becomes the only path.

## Alternatives rejected

- **Logging in on the host with the device-code flow.** The supported path, and
  it produces the same end state: one profile in the auth store, renewed by the
  release. It was run, and it works. It is rejected as the standing mechanism
  because it puts a human and a browser in the middle of every rebuild, which is
  the cost ADR 0031 exists to avoid. It stays as the recovery above.
- **Re-delivering the Codex file on a schedule.** The only source of a fresh copy
  is a machine whose Codex CLI is refreshing it, so this makes the deployment
  depend on a developer's laptop being switched on, and on a push that nothing
  schedules and nothing notices missing.
- **Installing the Codex CLI on the host so it renews its own file.** Adds a
  second runtime, and the CLI renews only when it is run, so it needs a timer
  whose failure is as quiet as the one being fixed.
- **An OpenAI API key.** Never expires and would end the question outright, but
  it leaves the subscription route ADR 0017 chose and changes the cost model from
  flat to per-token.
