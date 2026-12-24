# ADR 0133: Follow OpenClaw's extended-stable release, and move to 2026.11.33

**Status:** Accepted; amends ADR 0053 on where the pinned version is recorded,
ADR 0071 and ADR 0072 on how the delivered credential is adopted, ADR 0072 on
the compaction trigger and on the deploy carrying no migration, ADR 0077 on when
compaction runs, ADR 0078 and ADR 0080 on injections joining a running turn,
and ADR 0080 on the heartbeat setting; amended by ADR 0141 on when a deploy
runs the state repair, and by ADR 0162 on the release channel and the compaction
threshold
**Date:** December 15, 2026
**Evidence:** observed against `openclaw` 2026.11.33 from a local run while
answering issue #555

## Context

The pin sat at 2026.9.6, 38 stable releases behind the main line. Every month of
those releases migrates the state databases one way and moves defaults this
project relies on, so a move is an audit rather than a bump. OpenClaw also
publishes an `extended-stable` build, which it describes as its LTS: a month's
line with security, reliability, and model-support fixes backported.

## Decision

**Follow `extended-stable`.** The package manifest names the dist-tag and the
lockfile pins the build, which is what the host installs. Dependabot
proposes the build a dist-tag names when the requirement is that tag, for
version and security updates alike, so its pull request is always the next
extended-stable build and never a main-line one.

**Take 2026.11.33.** What moved, established by running it:

- **Injections queue to keep their silence.** A `chat.send` turn now runs on the
  Gateway's own internal channel, where a result is always owed: when the agent
  ends an injected turn in `NO_REPLY` after calling a tool, the release writes
  a summary and delivers it, so every quiet wake, job, and event reached the
  owner. A turn started through the Gateway's `agent` method on the owner's
  channel, marked as the system speaking, may still end silently, and its
  reply is still delivered there. Injections use it. It cannot join a running
  turn, so an injection that arrives during one now follows it. ADR 0078
  rejected queueing because nothing then steers; the release has made steering
  the costlier of the two.
- **Compaction fires at three quarters of the route budget**, 204,000 of
  272,000 tokens, whatever the reserve. The cap is a constant in the release
  rather than a setting, and declaring a different `contextTokens` to move it is
  ruled out for the reason ADR 0072 gives. A turn that crosses it inside a tool
  loop now compacts before its next model request rather than after delivery;
  no setting short of turning compaction off reaches that, and it cannot hold a
  written reply, since no request follows the final answer.
- **The heartbeat and Skill Workshop settings are gone.** Configuration
  validation rejects both keys. The release's periodic check is now an ordinary
  scheduled job that only its interactive setup creates, and Skill Workshop is a
  plugin that `plugins.allow` keeps out.
- **The `minimal` profile carries `presence`**, which reports who is connected
  to the Gateway, their devices, IP addresses, and approximate location. It is
  denied, with the rest of its group's new members.
- **The release's catalog defines `gpt-6.1-sol`**, so the model entry keeps only
  its name and budget. Left to the catalog, the subscription route's budget
  would be 500,000 tokens, which the release calls an estimate rather than a
  limit.
- **The deploy delivers the credential as the release's own auth-profile
  file.** The shared OAuth file it delivered before is a legacy import the
  release has scheduled for removal; the per-agent auth-profile file is the
  import it still supports. Doctor adopts it with the configuration held
  read-only, since it refuses to run under the immutable mode at all, so it
  changes the state and nothing else, and the configuration directory no longer
  has to be writable by the agent's group.

**Every deploy runs the release's state repair.** Each release migrates the
state an older one wrote, refuses to start until it has, and carries every
migration from older states in its own repair. So every converge stops the
gateway and runs that repair with the configuration held read-only, seeding a
credential first where the store holds none. A deploy that happens to install a
newer release moves the host's state with it, and any other finds nothing to
do. Nothing in the repository is specific to a release, which is what ADR 0072
avoided by carrying no migration at all.

## Consequences

- An event or job that arrives while the owner is mid-conversation is handled
  after that turn rather than inside it, so a job due before a deadline starts
  as late as the turn ahead of it runs long.
- An existing installation moves to a newer release by being deployed. Going
  back means restoring the backups the repair writes beside each database it
  migrates, since an older release refuses a database a newer one has touched.
- Every deploy stops the gateway briefly before the repair, as it already
  restarted it at the end.
- The release keeps the full assembled prompt out of the session trajectory
  past a fixed size, so the deploy's context artifact establishes what it did on
  2026.9.6 and no more.

## Reconsideration triggers

Revisit when:

- a release lets a `chat.send` turn from the system end silently, or gives the
  `agent` method a way to join a running turn;
- a release makes the compaction trigger configurable, or moves it again;
- a measured limit for the subscription route replaces the documented 272,000.
