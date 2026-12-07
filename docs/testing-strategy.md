# Testing Strategy

**Status:** Durable verification source of truth  
**Related:** ADR 0040, ADR 0044, ADR 0084, `docs/product-spec.md`, `docs/architecture.md`,
`docs/context-plan.md`, and `knowledge/strategy.md`

## 1. The governing rule

**Text is not tested.**

Tests of code need no argument for their place. What this project does not do
is check text: tests and standing checks whose subject is documentation,
prompts, skill or agent prose, exact wording, or whether two documents agree,
and catalogs of manual behavior exercises. Text changes with nearly every edit
and is read by whoever and whatever uses it, which is where its mistakes
surface; a check over it costs maintenance on every edit and rarely catches
what reading would not. A new check of that kind needs a failure that is both
silent and expensive. The ones already in place stay.

This project manages fantasy leagues. Its worst outcome is a bad lineup, nobody
is on call, no money or safety is at stake, and its deadline is set by the
season. A verification plan beyond the tests a change carries and what ordinary
use reveals buys nothing here, and one that cannot be satisfied inside a task
does not slow work down: it gets skipped.

ADR 0040 records why the earlier verification plan was cut, and ADR 0084 why
tests of code fall outside that.

## 2. What is verified, and how

### 2.1 Tests of code

Automated tests cover code the project writes, among it:

- `fantasy-engine` — scoring including custom and negative rules, player and
  slot eligibility, lineup legality, locked players, optimizer output and its
  determinism, and normalized state fingerprints;
- `espn-fantasy` — response parsing into normalized models, including missing,
  optional, reordered, and unexpected fields, and error/retryability
  classification;
- the current fantasy reference renderer — deterministic output for a given
  canonical state, and the delimiting of source-supplied text as untrusted
  data.

Tests are written for the behavior being built, not against a checklist written
before the code existed.

Property-based tests and comparison against an exhaustive oracle for small
rosters stay available where they are cheaper than the equivalent example
tests — the optimizer is the plausible case — but neither is required.

### 2.2 Standing checks

Three checks run on every change:

- **secret and credential scanning** of the whole history, not only of the
  change in front of it;
- **`ruff`** for lint and format;
- **`mypy`** on public and cross-package interfaces.

Secret scanning is the one genuinely silent and permanent failure in the
project. Publication is intended, and a leaked `espn_s2` in git
history is not repairable by a later commit. It runs as a pre-commit hook as
well, because the cheapest place to stop a credential is before the commit
exists, and its patterns are asserted against the values this project holds:
neither ESPN session value looks like a credential to a generic rule, and a
rule that stopped matching would leave every scan reporting a clean
repository. `ruff` and `mypy` are seconds of runtime and stop agent-written
code from rotting quietly between reviews.

Other static checks — Ansible lint, schema validation,
dependency consistency, relative-link checking, whitespace — are adopted when
the scaffolding makes them free. They are not standing requirements and none
of them gates a change on its own.

### 2.3 Discovery

Most of what this project needs to learn is discovery rather than testing:
how ESPN behaves in a live league, what the pinned OpenClaw release
actually does with sessions, delivery modes, MCP children, context assembly,
and the capability catalog.

This work is real and mostly unavoidable. It happens once, by hand, when the
behavior is configured or first observed, and its output is a dated note under
`docs/research/` — not a replayable suite. `AGENTS.md` already establishes
that directory as the home for observations that authorize no feature.

Do it to the extent needed to know the answer and to be confident in what was
built. Do not convert it into a standing harness.

### 2.4 Verification by use

Model behavior is verified by running the development installation against a
test league and watching what it does, writes included.

This is a weaker guarantee than an exercise catalog claims to offer and a
stronger one than a catalog delivers, because it exercises the real prompt,
the real context assembly, and a real league rather than a toy situation. A
league with a completed draft and populated rosters is not a toy: what makes
an exercise catalog weak is the situation it invents, not the league it runs
in.

Nothing in development or research connects to a real league. What an owner
judges from watching their own installation is listed with the other manual
checks in §6.

An observation that reveals a genuine behavioral gap is fixed where behavior
is determined: `knowledge/strategy.md`, the skill's procedure text,
`docs/conduct-policy.md`, or the capability surface. It is not recorded as a
test case.

Automated project tests do not invoke an LLM.

### 2.5 Deployment-time inspection

Two things about a deployed agent are invisible from anywhere else, and both
fail silently. They are inspected at deployment and the result is recorded.

**Capability absence.** Prohibited capabilities must be
**absent** rather than rejected at invocation. Absence is established by
inspecting the effective provider, agent, channel, and sandbox catalog. A
rejected call proves nothing, because a capability present but denied still
consumes schema, still appears to the model, and still changes behavior.

The same applies to the workspace boundary: that repository-controlled paths
are not writable, and that `USER.md`, `MEMORY.md`, and `APPROVALS.md` are. Both halves are
inspected against the assembled workspace rather than against file modes,
because a read-only mode does not stop the
workspace-scoped tools. A third assertion belongs with them: that no new path
can be created in the workspace root. Nothing the agent holds should be able
to, and a dated `memory/` note that appeared there would be retrievable by the
retained memory tools and would grow unnoticed.

**Context composition.** The deploy must emit the
complete assembled context with component boundaries and token counts. Four
assertions run against that artifact, each catching a failure that would
otherwise pass unnoticed:

- **injected size equals raw size for every bootstrap file.** Exceeding
  `bootstrapMaxChars` or `bootstrapTotalMaxChars` truncates the injected copy
  while leaving the file on disk intact, so the artifact and its source look
  identical and the agent quietly loses memory, policy, or mechanics;
- **the context plugin added to the system prompt at all.** Which of its
  blocks arrived is not asserted from the recorded length; the plugin records
  a turn that lost one, and the health collector alarms when that keeps
  happening;
- **the measured total sits within the route's effective budget**, recorded
  against the estimate it replaces;
- **no credential value or fragment appears anywhere in the assembled text.**

These are mechanical. Whether the context is *coherent* — everything a use
case needs, nothing contradictory, nothing extraneous — is judgment, and §6
records it as a manual check. Automating it would rebuild the prose validators
ADR 0040 removed.

## 3. Fixtures and test data

Fixtures are written when a test being written needs one. There is no
standing fixture program and no labeled corpus to maintain.

### 3.1 Fixtures are written, not captured

A live capture is how a wire shape is learned, and it stays on the machine that
made it. What gets committed is a fixture written by hand from that capture,
carrying only the fields the parser reads.

What a capture holds that a written fixture does not is the field nobody knew
existed. That is a development-time need, met by keeping the capture locally,
rather than a reason to commit it.

A research document is not a fixture. A capture is transcribed into
`docs/research/` verbatim, because a payload nobody can re-read is a finding
nobody can revise, and that transcription is what a hand-written fixture is
built from. Credential material is the exception: it is replaced by a named
placeholder that preserves the shape, as `{SWID}` does, since the shape is
itself part of what the wire expects. Test-league, team, and player identifiers
are recorded as observed, because a claim verified across separate leagues
stops being checkable once they collapse into one placeholder.

A committed fixture must not contain:

- `espn_s2`;
- full `SWID`;
- authorization/cookie headers;
- Telegram or Gateway tokens;
- provider refresh/API tokens;
- personal email addresses;
- private league chat;
- unnecessary real names, league names, or other identifying text.

Writing the fixture rather than reducing a capture to one is what makes that
list hold by construction instead of by a step somebody has to remember.
League, team, owner, and player identifiers are synthetic and stable, and are
written as repeated groups rather than as plausible-looking values: an
identifier a reader cannot tell from a real one is one the scanner cannot tell
either. §2.2's secret scanning is the backstop under all of this, not the
control. ADR 0044 records why this replaced sanitizing a capture in place.

### 3.2 Live data and the test leagues

Self-created test leagues are the environment for every ESPN question the
project has: wire shapes, transaction behavior, draft protocol, and settings
variations. They cost nothing and hold nothing: any write, any setting, and
any reset is made whenever the work wants it, with nothing to confirm, undo, or
report. Nothing in development or research connects to a real league, and no
capability may depend on a particular league's configured values.

Two test accounts hold a team each in every test league, one league
commissioner and one ordinary manager. That pair is what makes the ordinary-manager surface checkable, which
is the open question about the `draftStrategy` board write, and
it makes the whole trade proposal path stageable rather than waited for: one
team proposes, the other declines or lets the offer expire.

The review vote is stageable too, and was once thought not to be. A third
account holds the other teams, and ESPN accepts a veto from a team party to the trade as
readily as from one that is not, so even two managed teams can exercise it. A
capability depending on the vote is verified live rather than by fixture and
reasoning.

The commissioner account configures a league to suit an experiment, so a
setting a question depends on is arranged rather than waited for, and a league
an experiment has used up is replaced by creating another.

**A default matters only for a setting ESPN does not expose.** Where the value
is readable, the league's own state answers the question and what ESPN defaults
to changes nothing: current state is already the source for
what a league has set. Check exposure before treating a default as worth
establishing, because most are not.

Where one does matter, read it from a league created for the purpose, since the
interface does not distinguish a default from a value somebody set.

The leagues are a pool in which each checkout holds one of its own.
`CONTRIBUTING.md` carries the credentials, the pool, and how to use them.

A new write is exercised live in a test league as soon as it exists: submit
it, read the state back, and repeat it as often as the work needs.

Live credentials stay outside the repository and CI logs. Credential-bearing
test messages use unmistakably synthetic cookie-shaped values, and tests must
assert that rotation arguments do not enter snapshots, logs, or failure
messages.

## 4. Writes in an installation

How far a write gets in an installation is that installation's own setting:
disabled, dry-run, or enabled, and disabled unless it says otherwise. The
development installation enables every write.

A write the default stance makes without asking is exercised in a test league
before it ships.

### Write-path safety is a product feature

Dry-run, response classification, and the global write disable are runtime
behavior the reliability rules require.

They appear here only because this document once described them. Reducing
verification does not remove them.

Pre-write revalidation and the verification read were on that list until
ADR 0048 moved them to the agent. Classification names an unacknowledged write
as its own outcome; reconciling one is a move the agent makes when it sees it.

## 5. What a change carries

A change carries the tests for the behavior it adds and the three standing
checks.

That is the whole obligation. There is no change-type matrix; a matrix that
enumerates required checks per change type is the mechanism ADR 0040 removed,
because it grows without bound and nothing detects when it stops being true.

## 6. Checks that stay manual

Some things are judged rather than asserted, and no automation is planned for
them:

- whether a lineup or trade recommendation is genuinely useful;
- whether Telegram presentation and conversational continuity work on a phone;
- reviewing committed fixtures for identifying content no pattern catches;
- whether notification volume is useful rather than noisy;
- whether the current reference is comprehensible and attention-efficient on a
  representative large league state;
- **reading the assembled context artifact from §2.5** — whether every use
  case has what it needs, whether two instruction layers contradict each
  other, and whether anything present has stopped earning its tokens. This is
  the review `docs/context-plan.md` §5 calls for, and the artifact is what
  makes it possible. It attaches to a deploy that changed context composition,
  not to a calendar;
- deciding the default write stance and strategy preferences.

Record the date, environment or version, observed result, and limitations when
the result is worth keeping.
