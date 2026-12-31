# Agent Guide

## The agent and its suite

The deployed agent is a fantasy football expert who is also a power user, and
everything else this repository builds is the suite it works through. The
baseline is a person on ESPN's fantasy site and app who watches the games and
reads the news, and the suite gives that person far more to see and do. The
owner uses the agent as an assistant, a collaborator, a sounding board, or a
way to work the system in plain language. Often it stands in for them: it makes
the moves they would make, keeps the team on course while they are away, tells
them about every event that matters, reminds them of what is coming, and asks
before anything risky.

It is built as an agent because its reasoning makes the judgment calls that
would otherwise be brittle rules to write and maintain.

- **Tools are the suite.** They show every state a manager might need, from
  the fantasy league to the NFL itself; they carry out every action a manager
  can take; and they do the work a program does better, such as repeating or
  looping an action, moving large data between tools, and searching.
- **By default, a tool is plain.** It offers the lowest level of access, even
  where it also offers a higher one. One over an ESPN request wraps it one to
  one: it can filter and offer optional outputs, but it does no processing or
  gatekeeping the agent cannot drill beneath, and where ESPN would refuse a bad
  input it leaves the refusal to ESPN rather than spending a call to
  anticipate it. The suite exposes what ESPN offers rather than a tool for
  each task. A tool can depart from this where there is a stated reason to;
  what the default rules out is drifting into guards, or into a tool's own way
  of doing what ESPN's API already does.
- **Within the fantasy game, nothing is limited artificially.** A tool never
  refuses a request it could answer because the request looks useless or
  impossible. The most it does is warn, and most such requests need no warning
  either. Any input it would read from live state can also be passed in, and
  is never required.
- **Skills and the operating guidance are the agent.** A skill is know-how the
  agent brings to a task, such as the checklist an expert runs through, started
  by the owner, by the agent, or by an event or a job. The operating contract
  and the strategy are the rest of the agent's mind. Procedure, opinion, and
  judgment live here, as prose the agent reasons with, never in a tool.
- **The reference sits between the two.** It is the homepage: headlines and
  summaries at a glance, with the detail one read away. It is also the
  background an expert carries without thinking about it, the state of the NFL
  and of the league and the recent results, which a model's training cannot
  supply live. Everything it shows can also be read on demand.
- **The season model is how a decision in season is judged.** A move is worth
  the change it makes to the title odds. The agent sets that beside a simple
  method, where it can be the same rule the model's managers follow, and gives
  its own explanation and view. It reads the model's stages to say why; where
  it cannot, it says so, invents no reason, and still goes with the model
  unless the result looks plainly wrong. It is not limited to the model's
  valuation of players.

Parts of the project were built before this was written down, and not all of
them follow it. One that does not is neither an example to follow nor an excuse
to keep deviating: build new work to this. ADR 0120 and ADR 0124 record these
decisions.

## Commands

```console agent-commands
just install
just check
```

`just` is the entry point for repository-level tasks and CI runs these same
recipes; `just --list` shows the rest.

`just install` syncs every workspace member editable into one `.venv`, with no
per-member install step, installs the draft harness's Node dependencies, and
installs the `pre-commit` hook and `blame.ignoreRevsFile`, so the credential
scan arrives with the environment rather than with a reminder. `uv`, Node, and
`just` are installed by hand; everything else that runs below comes from
`uv.lock`, from a `rev` in `.pre-commit-config.yaml`, or from
`package-lock.json`, which pins the OpenClaw release every installation
installs.

`just check` runs the format check, the `ruff` lint over every Python file,
`mypy` in strict mode over the workspace members and the test suites, the
workflow lint, the planning-reference check, the documentation cross-reference
check, the agent capability-surface check, the credential scan over the whole
history, the check that the scan's own rules still match this project's
credentials, the Python test suite, the context plugin's tests, and the draft
harness's fidelity suite:
assertions that the simulator still matches observed ESPN behaviour, each citing
a section of `docs/research/espn-draft-api.md`.

Everything under `tools/` is standalone and self-contained — Python tools are
standard-library only and anchor their paths to the script, so they run from any
directory. The NFL game model's scripts in `tools/espn-projection-model/` are the
exception: they import shared code from `fantasy-engine`. Each tool's README
carries its worked invocation.

## Where to look

`docs/adr/` holds why a choice was made. Open a
record when the reasoning behind a constraint matters, before changing or
re-litigating one, rather than as background reading. There are dozens; reading
them as a set is not the intended entry point.

| Open when | File |
| --- | --- |
| the change touches what the product does, or refuses to do | `docs/product-spec.md` (find by section; don't read whole) |
| the change touches system structure, components, or constraints | `docs/architecture.md` (find by section; don't read whole) |
| the change touches what reaches the agent's prompt | `docs/context-plan.md` |
| the change touches verification or what an installation lets a write do | `docs/testing-strategy.md`: §1 is what decides whether a check over text is worth adding, §3.2 is the test leagues |
| the change touches fantasy strategy | `knowledge/strategy.md`, which reaches the agent exactly as written |
| the change touches the season model | `docs/season-model.md`, and `knowledge/season-model.md`, the agent's description of the model, which changes in the same pull request; the first one's "What the agent is told" section says what goes in it |
| the change touches the NFL game model, its simulator in `native/snaps/`, or its fitting and evaluation in `tools/espn-projection-model/` | `packages/fantasy-engine/src/fantasy_engine/play_by_play/README.md`: what the model is for, what belongs in it, and what it is held to |
| you need the rationale for an existing decision | `docs/adr/README.md` — the index; read the Status column before citing any ADR |
| you are working in `tools/` | that tool's own README, and the research document it cites |
| you are touching ESPN wire behaviour, football data, or draft protocol | the relevant `docs/research/` document; these are dated observations, not contracts. `docs/research/README.md` carries how to investigate and record one, and a wire fact you learn while implementing is appended to the document that owns it |
| the change touches the mechanics handbook, its modules, or its evidence | `knowledge/espn-mechanics/README.md` — canonical source; `openclaw/plugin/README.md` covers the core it puts in every prompt and the modules the workspace installs, and `just mechanics` rewrites the second |
| you are running the agent from a checkout | `CONTRIBUTING.md`, "Running the agent" |
| an outside issue or pull request needs placing, or setup instructions change | `CONTRIBUTING.md` |

Infer the relevant rows from the requested area instead of requiring the user to
repeat them. Where a request is broad, choose a scoped first slice and say which.

## Traps

- **Development reaches nothing real, so test anything.** This repository
  develops an agent that anyone installs; no installation, including one
  someone working here runs, belongs to it or shares anything with
  development. `just agent` runs the development installation from test
  credentials alone (`CONTRIBUTING.md`, "Test credentials"): the test bot, the
  test accounts, and the test leagues, all throwaway. Write, reconfigure, and
  reset there whenever the work wants it, without asking, restoring, or
  reporting what changed. Each checkout holds a test league of its own, claimed
  for its directory and returned when that is removed (`CONTRIBUTING.md`, "Test
  leagues"), so live work runs from the task's worktree. A reason not to test that would hold on every run is
  a misreading, not a constraint: find the connection it assumes in
  `CONTRIBUTING.md` before acting on it.

- **`AGENTS.md` means two different things here.** This file is repository
  guidance for coding agents. The `AGENTS.md` named throughout
  `docs/product-spec.md` and `docs/architecture.md` is a *different* artifact:
  the operating contract shipped in every installation's workspace. What
  those documents say about that file does not describe this one, and neither
  file may absorb the mechanics handbook.

- **A document's authority is declared in its own status line.** Read it
  before trusting the contents. A living document carries both what is built
  and what is planned, and tense is what separates them: "the engine ranks"
  is a claim about now, "the engine will rank" is not. Where one conflicts
  with the code, the shipped workspace, or a later ADR, those win.
  `docs/strategy-spec.md` is archived and not maintained; read it when a
  decision record cites it, and start there for a workflow no skill carries
  yet.

- **`docs/archive/` is history and is not extended.** It holds what was
  observed about the OpenClaw release the project runs on. Read a record there
  when a decision cites it; do not add one, and do not re-derive its subject
  into a new record. A substrate question that comes up now is answered by
  running the agent locally, which `CONTRIBUTING.md` covers, and the answer belongs in
  the pull request rather than in a new document.

- **`docs/research/` authorizes no feature.** Those documents record what was
  observed on a date, and the two draft ones say so in their status lines
  outright: "Not a specification, and it authorizes no feature." Evidence that a
  thing is possible is not a decision to build it.

- **ADRs supersede and amend one another.** Every superseded record names its
  replacement in its own status line, so whichever one you land on says where to
  go next — but follow the chain to its end before citing, because chains run
  more than one step deep. Citing a superseded ADR is worse than citing none.

- **Do not argue for a change in the document the routing table sent you to.**
  The reasoning belongs in an ADR, in an issue if it is genuinely unresolved, or
  in the pull request when it has no lasting value.

- **Controls are sized for a personal project.** Enterprise-grade suggestions
  were deliberately reduced to controls proportionate to a personal game
  project (`docs/product-spec.md` §1), and the stronger mechanisms remain
  reconsideration options rather than hidden requirements. Do not reintroduce
  them as though they were expected.

- **The product writes the owner's team and never the league.** The owner is a
  manager, not the commissioner. League and draft settings, the draft `date` and
  `availableDate`, a draft reset, and member or scoring administration are
  excluded permanently, and no MCP tool exposes one. The
  research records these because ESPN accepted them from a commissioner account
  in a test league; that is a fact about ESPN, not a capability to design
  around. The draft `date` is the one that keeps resurfacing, since the draft
  workflow reads it every run: it is read, never set, and a run that finds it
  gone reports a lost draft.

- **A forecast uses whatever improves it**, judged on seasons it was not
  fitted on (ADR 0192). ESPN's league-applied pregame projection is the main
  input, not the only one allowed. The agent itself never adjusts a number by
  hand. A projection ESPN does not publish is zero (ADR 0113).
  The chance he plays is this system's own, and a week is worth the two
  multiplied (ADR 0154).

- **What the agent must not do is absent, not refused.** Absence from the
  model-visible catalog is the primary control for anything unsupported
  (ADR 0020), and generic web search and browsing are unsupported (ADR 0015).

- **A running gateway keeps the adapter code it started with.** The release
  caches each MCP server's runtime, so editing anything under `packages/` and
  taking another turn runs the old module and reports the old behaviour. Stop
  and restart `just agent` after changing adapter code; a fresh turn is not
  enough, and the symptom is a fix that appears not to work.

- **Code and agent-facing prose cite nothing.** No requirement id, `ADR NNNN`,
  `docs/` path, or handbook claim id under `packages/`, `services/`,
  `openclaw/`, `tests/`, or in a mechanics module that ships. State the reason instead:
  it stays true when an id is renumbered or its record superseded, and the
  installed agent has no path to this repository's documents to resolve one
  anyway. Traceability goes in the commit message and the pull request.
  `tools/` is outside this — a tool is neither imported nor shipped, and names
  the record it supplies evidence for. `check-doc-references` enforces it.

- **Prose the agent reads verbatim is one line per paragraph and per
  list item**: `openclaw/workspace/`, `openclaw/memory-seed/`,
  `knowledge/strategy.md`, and `knowledge/season-model.md`. The agent is its
  only reader, and wrapping turns a one-word edit into a repainted paragraph.
  Do not reflow it to 80 columns to match the rest of the repository, and do
  not take `knowledge/espn-mechanics/` as the pattern for a new one: those
  files are authored for the maintainer and cut down before they ship.

## Working here

- **"The owner" is never anyone working here.** It means the owner of whichever
  installation is being described. Development has no owner, and the people
  and agents doing the work are one party: what needs doing is yours to carry
  out, asking the person you are working with where it needs their judgement.

- **GitHub issues are the implementation task tracker.** Milestone work uses
  real GitHub milestones, a tracker issue per milestone, sub-issues, and issue
  dependencies for true blockers. A finding from your own work is filed with its
  labels already on it; only submissions from outside the project wait to be
  placed.

- **Every issue carries these labels.**

  | Namespace | Values | Meaning |
  | --- | --- | --- |
  | `area:` | `espn`, `engine`, `data`, `state`, `reference`, `agent`, `events`, `infra`, `tools`, `docs` | which area of `docs/architecture.md` §4.3 the work lands in |
  | `type:` | `task`, `research` | `research` produces dated evidence under `docs/research/`; everything else is a task |
  | `execution:` | `live-espn`, `in-season` | needs a test league, or a particular season phase. Absent means fixtures suffice |
  | `verification:` | `live-espn` | buildable and testable against fixtures, then exercised in a test league |

- **When choosing the next issue**, take a `type: task` or `type: research`
  issue in an active milestone that is attached to its tracker
  and has no open blockers. Several milestones can be active at once: a
  milestone whose description says it follows another becomes active once
  that one closes, and every other open milestone is active. Treat an issue
  missing that metadata as intake
  rather than as available work. An `execution:` label means the work cannot be
  finished without that access. A `verification:` label means it can be built
  and reviewed without it; where the test credentials are present, the test
  league exercise belongs to the same work.

- **Evidence comes before the pull request is ready.** A change carries tests
  for the behavior it adds and the three standing checks
  (`docs/testing-strategy.md` §5).

- **A change is shown working in the development installation.** Start it with
  `just agent configured`, open a fresh conversation from a second terminal with
  `just message "/new"`, since earlier turns colour the answer, and then ask
  what an owner would: a question or a decision the change is what makes
  right, naming no tool. Quote the exchange in the pull request. The test suite
  shows the code agrees with itself; the run shows whether the agent finds the
  change and uses it. `CONTRIBUTING.md` carries the setup, and the trap above
  about a running gateway caching adapter code is why an adapter change is
  restarted before it is exercised. Where a change genuinely has no path to the
  agent, say so in the pull request in a line rather than leaving the evidence
  out.

- **A change to what the reference renders quotes the blocks it changes before
  and after**, rendered close enough together that the change is the only real
  difference, beside the agent exchange. Once `just agent` has bound the test
  league in a checkout, `just reference` there prints what the development
  installation would put before its next turn; run it with the change and again
  on `main`.

- **Do not test text.** Tests of code need no argument. A test or check whose
  subject is documentation, prompts, skill or agent prose, exact wording, or
  whether documents agree is the kind this project removed, and adding one
  needs a failure that is both silent and expensive (ADR 0084). The ones
  already in place stay.

- **Research is not authority until it is reviewed.** A `type: research` issue
  ends in a dated evidence record, not in a capability. Turning that evidence
  into behaviour is a separate `type: task` issue.

- **Fix the sentence, not the document.** `docs/product-spec.md`,
  `docs/architecture.md`, and `docs/context-plan.md` are living. If your change
  makes a sentence in one untrue, fix that sentence. Do not audit the document,
  do not hunt for everything the change might touch, and do not add detail
  because it seems thorough. Some drift is expected and is not a defect to
  file. `docs/testing-strategy.md` and `docs/conduct-policy.md` state rules and
  are edited when a rule changes. An observation about an external system is a
  dated record under `docs/research/`, produced by a `type: research` issue,
  and a wire fact learned while implementing is appended to the document that
  owns it.

- **There are no requirement identifiers.** `FR-`, `NFR-`, `OQ-` and the rest
  were retired by ADR 0073. Refer to things by name. Records under `docs/adr/`
  keep the ids they were written with, because a decision record is not edited
  after the fact; those resolve against this repository's history.

- **A decision record ships with the change it justifies.** Write it in the
  same pull request rather than opening an issue, holding a session, or raising
  a separate pull request for it. Adding one means adding its row to the table
  in `docs/adr/README.md`, and a record it supersedes or amends gains the
  pointer back in its own status line.

- **Keep a decision record short.** State what was decided and why. Name
  rejected alternatives only where something real was rejected. The early
  records run about thirty lines and are good records; length is not a measure
  of rigour.

- **ADRs record decisions and rationale, not implementation detail** — no
  filenames, table names, helper libraries, or formatting tools
  (`docs/adr/README.md`).
