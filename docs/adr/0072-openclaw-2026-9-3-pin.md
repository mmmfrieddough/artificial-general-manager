# ADR 0072: Move the pinned release to 2026.9.3, and take its defaults where they moved

**Status:** Accepted; amends ADR 0018 and ADR 0055 on the compaction reserve,
ADR 0059 on where the wake's procedure lives, ADR 0047 on the owner entry and
the scheduler the tick reconciles with, and ADR 0071 on how the delivered
credential is adopted; amended by ADR 0133 on the compaction trigger, on how
the delivered credential is adopted, and on the deploy migrating state
**Date:** September 9, 2026
**Evidence:** observed against `openclaw` 2026.9.3 from a local run while
answering issue #408

## Context

The pin sat at 2026.7.1, where two messages arriving on one session during an
active run destroyed both: the second was accepted into the run, the run ended
in `EmbeddedAttemptSessionTakeoverError: session file changed while embedded
prompt lock was released` with no reply, and the accepted message was left on a
transcript branch nothing ran. That is the failure ADR 0032 and `FR-CONV-014`
are written against, and it is not configurable away.

A release move is not a free upgrade here. Nine records defer to the pinned
release for a claim they do not re-derive, and the release ships defaults this
project deliberately overrode. What follows is what moved, established by
running the release rather than by reading its notes.

## Decision

**Take 2026.9.3.** The collision is fixed and nothing observed argues for
staying. `package.json` is the single pin, and the host installs from it, so
one line moves the deployment and a local run together.

### The reserve is the release's now

`compaction.reserveTokens` is rejected outright. The release raises the
runtime's own figure to a floor of 20,000 and caps it at a quarter of the route
budget, so the post-turn check fires at 252,000 of 272,000 rather than the
222,000 that ADR 0018 chose and ADR 0055 kept. `FR-COMPACT-001` asks for 50,000
reserved or a trigger near 80 to 85% of the active window, and neither is
reachable through configuration.

**Accept the higher trigger.** ADR 0018 picked 50,000 to avoid the release's
own default, on the stated worry that a smaller reserve "may begin a new task
too close to the active limit". Measured, that worry does not survive: the
fixed context of a real turn is 28,822 prompt tokens, 10.6% of the budget, so a
task starting from a post-compaction baseline has around 200,000 tokens of room
rather than the 170,000 the old threshold left. The trigger moving later makes
compaction rarer, and ADR 0018's own reconsideration trigger, fixed context
past roughly half the budget, is nowhere near.

What genuinely shrinks is room for a turn that crosses the line and keeps
going: 20,000 tokens rather than 50,000 before it overflows inside the same
turn. `FR-COMPACT-004` already answers that by bounding tool results outside
the model, and the release's two pre-turn triggers and its overflow recovery
remain the backstops ADR 0055 described.

**Do not understate `contextTokens` to hold the band.** The ratio is
`(budget - 20,000) / budget`, so holding 85% needs a declared budget near
133,000, roughly half the route's. That buys a number at the cost of the
context the handbook decision in `OQ-CONTEXT-04` is still being taken against,
and it makes the field stop meaning what it says.

`compaction.mode` stays `default`, now as a pin rather than an opt-out: this
release resolves an absent mode to `default`, where the previous one resolved
it to `safeguard`. A default that has moved once can move back.

### The wake has one surface, not two

The release retired `HEARTBEAT.md`: it neither creates one nor reads one, and
heartbeat turns take the same system prompt as any other turn, so the section
that carried heartbeat guidance is gone along with the flag that suppressed it.
ADR 0059 set that flag to keep the file off ordinary turns, having measured
2,371 characters of wake checklist on every owner message. The release now does
that completely, and ADR 0059's substantive half, the wake's procedure being a
skill any turn can read, is untouched and is the whole of what carries it.

**Delete the workspace's `HEARTBEAT.md`.** A file the runtime never reads is
weight and a trap for the next reader. The release's replacement is a per-job
scratch document in its own database, and nothing here writes one: the wake
prompt already names the skill, and a scratch that exists but reads as empty
makes the release skip the wake outright where no scratch at all leaves it
running.

### Defaults that had to be set rather than inherited

Each of these was inherited before and is now stated, because the release's own
value moved to one this project does not want. None announces itself.

- `agents.defaults.heartbeat.target` is `none`. The default moved from `none`
  to `owner`, and an `owner` target with no resolvable owner does not fall back
  to running quietly: it abandons the wake with `heartbeat skipped: no-route`.
- `plugins.entries.agm-context.hooks.allowConversationAccess` is `true`. A
  non-bundled plugin's conversation hooks are refused without it, and
  `before_prompt_build` is the hook ADR 0064 relies on, so the mechanics core
  and the strategy reached no prompt at all. The refusal is one startup line.
- `skills.workshop.autonomous.mode` is `off`. It defaults to `auto`, which
  enrols a weekly review job and lets the agent rewrite its own skills with
  ordinary file tools. The workspace is immutable by ADR 0019 and its skills
  are assembled from this repository, so an autonomous edit is either lost on
  the next deploy or a divergence from it, and adding to the agent's own
  capability is an ADR-level decision under ADR 0020 rather than a default to
  inherit.

### The scheduler tool was renamed, the owner is named, and the tick lost it

The agent-facing tool is `automations`. `cron` is the CLI command's name and
was the tool's own until this release. An allowlist naming `cron` passes
validation and produces no tool, which is why the capability-surface check now
rejects the old id as well as requiring the new one.

The rename is not the whole of it. `automations` is an owner-gated
control-plane tool, withheld from any turn whose sender is not the owner, and
ADR 0047 set `commands.ownerAllowFrom` to a wildcard so that every turn would
count. Observed on this release through a Telegram test bot:

| Turn | Owner entry | `automations` |
| --- | --- | --- |
| the owner's direct message | wildcard | absent |
| the owner's direct message | the owner's Telegram entry alone | present, and used |
| a heartbeat on the main session | the owner's Telegram entry alone | absent |
| a heartbeat on the main session | wildcard and the owner's entry | absent |

**Name the owner instead of using a wildcard.** A wildcard now grants the
scheduler to nobody, so the owner's own conversation had none either. The
entry names one installation's owner, so it becomes an installation value
again, reversing ADR 0047's move to portable configuration. The portable
configuration must not carry the key at all: an include concatenates arrays,
so a value there is added to each installation's entry rather than overridden
by it, and the wildcard-plus-owner list is the one combination not observed on
a direct message.

**The tick still has no scheduler.** No entry tried gives a scheduled turn the
owner flag, and the release's one exception retains the tool only for a
non-owner sender holding a Control UI admin grant, which a scheduled turn is
not. So the wake can read and report and cannot maintain a job, which is most
of what the `scheduled_jobs` skill directs it to do. That is ADR 0047's own
reconsideration trigger, and the replacement is a decision rather than
something to settle inside a release move: issue #411 carries it. Until then a
schedule changes when the owner asks for it in conversation.

### Retention still means something against a database

ADR 0050 warned that a release moving the session store would fail silently and
expensively, with the store growing unbounded. The store did move, to a
per-agent SQLite database, and `session.maintenance` survives intact:
`maxDiskBytes` is enforced on physical bytes, counting the main file, its `-wal`
file, and the files in the agent's sessions directory, with the release's own
80% high-water target still derived from it. It is a cleanup budget rather than
a hard ceiling, since protected history and unreclaimable pages can hold usage
above the target, which is what ADR 0050 already assumed of a rolling window.

### The repository carries no migration, and the deploy builds from nothing

This release refuses to start on state written by the previous one. The shared
state database needs a schema migration, the agent database moves from its
first schema to its nineteenth, and the auth profiles move out of the agent
database into the shared one. The only migration the release ships is its
doctor's repair.

**The deployed host was migrated once, on September 19, 2026, and nothing here
repeats it.** The repository describes a host built from nothing on this
release. There is one installation, it is disposable, and a second host doing
this move is not a case worth carrying code for. Session history was discarded
rather than imported, which the owner chose; the agent's curated memory lives
in the workspace and was untouched.

**Standing a host up from nothing is the requirement the deploy keeps.** A
store that holds no credential is the one thing a fresh host cannot resolve by
itself: the release refuses to start while a delivered seed sits beside an
empty store, and it offers no other automated way to install an OAuth
credential. `models auth paste-token` takes a single token with no refresh
token, which expires within hours and is the failure ADR 0071 records.
`models auth login --device-code` needs a browser. So the deploy reads the
store and runs the repair only where it is empty. That is how a credential is
installed, not a step a converged host repeats.

**Never run that repair against a store that already holds a profile.** It
attempts the seed, correctly declines to displace the stored profile, then
fails its own verification because the two differ, since the release has been
rotating the stored one since it was adopted. The failure is remembered and
every turn is refused until the seed is off disk. Running the repair
unconditionally is what took the deployed host down on September 19 for
fifteen minutes; the condition on an empty store is what rules it out.

A seed delivered to a host that already holds a credential is ignored, with a
line in the journal saying so. The adoption archives the seed beside the
original, and the deploy removes those copies so no credential is left at rest.


## Consequences

- Two messages on one session no longer destroy the run. The second is steered
  into the active turn at the next tool boundary, on the same transcript
  branch, and the in-flight tool call is cancelled with `Skipped due to queued
  user message`. Measured on a tool-heavy turn, 2.33 seconds from arrival to
  pickup and 6.08 seconds to a reply.
- **The newer message supersedes the older one's remaining work** rather than
  both being answered: the first task is abandoned at the boundary where the
  second arrives. That is the release's queue semantics rather than a
  configuration choice, and it is what issue #409 is about.
- **Going back means rebuilding, not reverting.** The state database is at
  schema 16 and `2026.7.1` refuses to start against it, reporting `uses newer
  schema version 16; this OpenClaw build supports 1` before it reads the
  configuration at all. With no migration in the repository either direction,
  an older pin is a host built from nothing on that pin.
- The configuration directory is writable by the agent's group, because the
  repair that installs a credential locks the configuration by creating a file
  beside it. The files stay root-owned and `OPENCLAW_NIX_MODE` on the unit is
  what keeps the gateway from rewriting its own configuration.
- The assembled-context artifact and the liveness collector read the runtime's
  databases rather than its retired files. Two of the artifact's sources moved
  rather than merely relocating: the injection report is on the session row
  because the trajectory truncates the block that used to carry it, and the
  plugin's contribution is no longer the difference between the compiled prompt
  and that report, since both are now pre-plugin. What shows it is the prompt
  the release records observing itself send, and a turn without that record
  now stops the artifact rather than passing it.
- The credential search in that artifact covers less than it did. The compiled
  prompt is under the trajectory's cap now that the plugin's block is outside
  it, so the comparisons hold, but the plugin's own block reaches the wire
  without being recorded as text anywhere.
- `chat.send` requires `idempotencyKey` and `client.id` is a closed set. The
  events service already sends both, so nothing here changed.

## Reconsideration triggers

Revisit when:

- compaction fires often enough at 92.6% that the post-turn cost is material,
  or a post-compaction baseline lands close enough to repeat;
- a release restores a scheduler grant to a scheduled turn, which would make
  issue #411's replacement unnecessary;
- a release changes how an owner entry is matched, since a wildcard stopped
  matching once already;
- a release moves the reserve again, in either direction;
- a release ships a migration path that works under the immutable
  configuration mode, which would remove the need to unset it;
- the plugin hook gate or the autonomous-skills default changes shape, since
  both are held by one line each.
