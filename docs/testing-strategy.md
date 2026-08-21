# Testing Strategy

**Status:** Durable verification source of truth  
**Last updated:** August 18, 2026
**Related:** ADR 0040, ADR 0044, `docs/product-spec.md`, `docs/architecture.md`,
`docs/context-plan.md`, `docs/strategy-spec.md`, and
`docs/open-questions.md`

## 1. The governing rule

**A test earns its place when the failure it catches is silent and
expensive.**

The distinction that matters is not formal versus informal, unit versus
integration, or automated versus manual. It is whether the failure announces
itself. A broken parser raises. A failed deploy does not come up. A wrong
lineup recommendation is visible in the message the owner is reading. A
mis-shaped MCP response fails at the call site. Catching a loud failure with a
test buys minutes of debugging and costs permanent maintenance.

This project is one supported installation with one user, on a deadline set by
the season it manages. Assurance beyond what ordinary use reveals buys nothing
here, and a verification plan that cannot be satisfied inside a task does not
slow work down — it gets skipped, which leaves review-by-reading as the only
real gate.

ADR 0040 records the reasoning, the alternatives, and what was removed.
Re-expanding this document is permitted; an addition is argued against the
governing rule, and a proposal that cannot name a failure which is both silent
and expensive does not qualify.

## 2. What is verified, and how

### 2.1 Unit tests on the deterministic core

Automated tests cover code the project writes:

- `fantasy-engine` — scoring including custom and negative rules, player and
  slot eligibility, lineup legality, locked players, optimizer output and its
  determinism, and normalized state fingerprints;
- `espn-fantasy` — response parsing into normalized models, including missing,
  optional, reordered, and unexpected fields, and error/retryability
  classification;
- the current fantasy reference renderer — deterministic output for a given
  canonical state, and the delimiting of source-supplied text as untrusted
  data.

Further packages gain tests as they gain logic worth being wrong about. Tests
are written for the behavior being built, not against a checklist written
before the code existed.

These exist for a specific reason. Agents write essentially all of this code
and the owner is present at two moments; without tests, reviewing ESPN parsing
by eye is the only gate, which is strictly worse than running the assertions.
They are a velocity measure, not a tax on one.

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
project. `OQ-PUBLISH-01` intends publication, and a leaked `espn_s2` in git
history is not repairable by a later commit. It runs as a pre-commit hook as
well, because the cheapest place to stop a credential is before the commit
exists, and its patterns are asserted against the values this project holds:
neither ESPN session value looks like a credential to a generic rule, and a
rule that stopped matching would leave every scan reporting a clean
repository. `ruff` and `mypy` are seconds of runtime and stop agent-written
code from rotting quietly between reviews.

Other static checks — Nix evaluation, Ansible lint, schema validation,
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

Model behavior is verified by running the assistant against the test league,
read-only, and watching what it does before writes are enabled.

This is a weaker guarantee than an exercise catalog claims to offer and a
stronger one than a catalog delivers, because it exercises the real prompt,
the real context assembly, and a real league rather than a toy situation. A
league with a completed draft and populated rosters is not a toy: what makes
an exercise catalog weak is the situation it invents, not the league it runs
in.

Nothing in development or research connects to the owner's own league. Only
the deployed installation reads it, and what the owner judges from watching it
there is listed with the other manual checks in §7.

An observation that reveals a genuine behavioral gap is fixed where behavior
is determined — `docs/strategy-spec.md`, the skill's procedure text,
`docs/conduct-policy.md`, or the capability surface. It is not recorded as a
test case.

Automated project tests do not invoke an LLM.

### 2.5 Deployment-time inspection

Two things about a deployed agent are invisible from anywhere else, and both
fail silently. They are inspected at deployment and the result is recorded.

**Capability absence.** `NFR-SEC-013` requires prohibited capabilities to be
**absent** rather than rejected at invocation. Absence is established by
inspecting the effective provider, agent, channel, and sandbox catalog. A
rejected call proves nothing, because a capability present but denied still
consumes schema, still appears to the model, and still changes behavior.

The same applies to the workspace boundary: that repository-controlled paths
are not writable, and that `USER.md` and `MEMORY.md` are. Both halves are
inspected against the assembled workspace rather than against file modes,
because `FR-MEM-013` records that a read-only mode does not stop the
workspace-scoped tools. A third assertion belongs with them: that no new path
can be created in the workspace root. Nothing the agent holds should be able
to, and a dated `memory/` note that appeared there would be retrievable by the
retained memory tools and would grow unnoticed.

**Context composition.** `NFR-OBS-013` requires the deploy to emit the
complete assembled context with component boundaries and token counts. Four
assertions run against that artifact, each catching a failure that would
otherwise pass unnoticed:

- **injected size equals raw size for every bootstrap file.** Exceeding
  `bootstrapMaxChars` or `bootstrapTotalMaxChars` truncates the injected copy
  while leaving the file on disk intact, so the artifact and its source look
  identical and the agent quietly loses memory, policy, or mechanics;
- **every component in the `docs/context-plan.md` §3 inventory is present**,
  and the current fantasy reference appears after completed history rather
  than nowhere;
- **the measured total sits within the route's effective budget**, recorded
  against the estimate it replaces;
- **no credential value or fragment appears anywhere in the assembled text.**

These are mechanical. Whether the context is *coherent* — everything a use
case needs, nothing contradictory, nothing extraneous — is judgment, and §7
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

### 3.2 Live data and the test league

A self-created test league is the environment for every ESPN question the
project has: wire shapes, transaction behavior, draft protocol, and settings
variations. It costs nothing, and nothing in development or research connects
to the owner's own league at any point. No capability may depend on a
particular league's configured values.

Two test accounts hold teams in it, one league commissioner and one ordinary
manager. That pair is what makes the ordinary-manager surface checkable, which
is the question `AS-ESPN-04` records about the `draftStrategy` board write, and
it makes the whole trade proposal path stageable rather than waited for: one
team proposes, the other declines or lets the offer expire.

One limit is structural. A trade between the only two managed teams leaves
nobody eligible to vote on it, so the third-party review vote cannot be
exercised. A capability depending on it ships verified by fixture and
reasoning, and is confirmed the first time it occurs for real. Say so in the
release record rather than implying parity with what was actually tested.

The commissioner account configures a league to suit an experiment, so a
setting a question depends on is arranged rather than waited for. Two kinds of
league are not experiments: one carrying a completed draft, and any league held
as a record of ESPN's defaults.

**A default matters only for a setting ESPN does not expose.** Where the value
is readable, the league's own state answers the question and what ESPN defaults
to changes nothing: `FR-REASON-014` already makes current state the source for
what a league has set. Check exposure before treating a default as worth
establishing, because most are not.

Where one does matter, it is perishable. The interface does not distinguish a
default from a value somebody set, so the evidence is the reading together with
the fact that nothing ever wrote to that league, and the first write to it
spends that permanently.

`CONTRIBUTING.md` carries the credentials and how to use them.

The first exercise of any new write:

- use reads first;
- use dry-run;
- select a reversible, low-risk action;
- capture explicit approval;
- verify the final ESPN state;
- reverse the action only when separately intended and legal, not as an
  automatic destructive cleanup.

Live credentials stay outside the repository and CI logs. Credential-bearing
test messages use unmistakably synthetic cookie-shaped values, and tests must
assert that rotation arguments do not enter snapshots, logs, or failure
messages.

## 4. Write rollout

Write access is enabled in four stages:

1. reads only;
2. dry-run of an intended write;
3. one reversible live lineup change, verified by a read;
4. remaining write categories as the workflows needing them are built.

A later stage does not become available merely because an earlier one
succeeded. This is the one piece of gate discipline worth keeping, because an
ESPN write against the owner's league is the project's only irreversible
action.

Every stage runs in the test league, where a lineup change is reversible and
costs nothing. The owner's installation inherits a write only once it has been
through them.

Autonomous writes remain disabled until the committed allowlist is non-empty
and each entry has been exercised.

### Write-path safety is a product feature

Dry-run, response classification, and the global write disable are runtime
behavior required by `NFR-REL-004`.

They appear here only because this document once described them. Reducing
verification does not remove them.

Pre-write revalidation and the verification read were on that list until
ADR 0048 moved them to the agent. Classification names an unacknowledged write
as its own outcome; reconciling one is a move the agent makes when it sees it.

## 5. What a change carries

A change carries the tests for the behavior it adds, the three standing
checks, and — where it touches an external surface — a dated note recording
what was observed and against which version or season.

Enabling a write additionally follows §4.

That is the whole obligation. There is no change-type matrix; a matrix that
enumerates required checks per change type is the mechanism ADR 0040 removed,
because it grows without bound and nothing detects when it stops being true.

## 6. How agents must verify their work

1. Read the product requirement, architecture section, ADRs, and open
   questions relevant to the capability before editing.
2. State any assumption needed to proceed; do not convert an open question
   into an answer silently.
3. Keep the change within one capability where practical.
4. Add tests for behavior worth being wrong about, and write a fixture only
   when a test needs one.
5. Run the narrowest relevant checks first, then whatever suite the touched
   package has.
6. For external behavior, cite the pinned version/season and the evidence
   used, and record it under `docs/research/` when it is new.
7. Inspect logs, tool outputs, and fixtures for secrets before commit.
8. Never execute a live ESPN write solely to see what happens. Use captured
   behavior, dry-run, and the §3.2 procedure.
9. Never claim a write succeeded without response classification and
   verification evidence.
10. Do not enable a write or an autonomous action merely because code
    compiles.
11. Report exactly which checks ran, their results, and any checks not run.
12. Update durable documentation and open-question status when research
    resolves or changes behavior.
13. Preserve unrelated user changes in the worktree.

## 7. Checks that stay manual

Some things are judged rather than asserted, and no automation is planned for
them:

- whether a lineup or trade recommendation is genuinely useful;
- whether Telegram presentation and conversational continuity work on a phone;
- selecting and approving low-risk live ESPN actions;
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
- deciding the autonomous-write allowlist and strategy preferences.

Record the date, environment or version, observed result, and limitations when
the result is worth keeping.

## 8. Exit reporting template

```text
Requirements addressed:
Files changed:
Checks run:
Manual/live checks run:
Results:
Assumptions/evidence:
Open questions or deferred checks:
```
