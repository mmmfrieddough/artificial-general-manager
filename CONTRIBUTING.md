# Contributing

This project is early in development. Small, focused contributions that match
the current implementation stage are easiest to review.

Read `docs/product-spec.md` §7, "Explicit non-goals and rejected approaches",
before proposing a feature. A number of plausible additions have already been
considered and declined there, each with its reasoning.

## Issues

Bug reports and project ideas are welcome through the issue forms. Blank issues
are disabled, so the forms are the way in.

**An accepted issue is not queued work.** Submissions from outside the project
begin as intake: they arrive without labels and enter the implementation queue
only when they are placed there deliberately. If you would like to implement
something, say so in the issue and wait for it to be placed before investing in
a large change.

Implementation work is organised with milestones, tracker issues, dependencies,
and a label scheme. `AGENTS.md` documents that machinery; it is not something a
submission needs to supply.

## Pull requests

Keep each pull request cohesive and reviewable. In the description:

- explain what changed and why;
- link the relevant issue, using `Closes #123` when merging should close it;
- list the commands you ran and their results, rather than asserting that they
  passed;
- call out documentation changes, limitations, and follow-up work.

**Keep the durable documents true.** A specification here may describe
behaviour before it is built, so a change has to move the documents in both
directions: implementing part of a specification must not leave that document
describing the behaviour as planned, and no document may describe unbuilt
behaviour as though it already exists. `AGENTS.md` explains how each document's
status line declares its authority, and which documents are historical rather
than current.

## Working locally

Three things are installed by hand: [`uv`](https://docs.astral.sh/uv/), Node,
and [`just`](https://just.systems/). Nothing else is a prerequisite. `uv`
resolves the Python toolchain from the workspace lockfile, and `pre-commit`
supplies the tools that are not Python, each pinned by the `rev` that names it
in `.pre-commit-config.yaml`.

`just` is the task entry point, and CI runs the same recipes, so a green local
run and a green CI run mean the same thing. `just --list` shows all of them. The
two aggregates are `just check` and, for the half still on Nix, `just nix-check`.

The application packages form one `uv` workspace and the draft harness carries
its own Node dependencies. This installs both, and installs the commit hook that
scans a change for credentials before it becomes a commit:

```console
just install
```

This runs what CI checks a change against: the Python formatting, the `ruff`
lint, the `mypy` type check, the workflow lint, the planning-reference check,
the documentation cross-reference check, a credential scan of the whole history
and a check that its rules still match, the Python test suite, and `verify`, a
fidelity suite asserting that the bundled ESPN draft simulator still matches the
behaviour recorded in `docs/research/espn-draft-api.md`:

```console
just check
```

The remaining tools under `tools/` use the Python standard library only. They
resolve their own paths, so they run from any directory, and each carries a
README with a worked invocation naming anything else it needs, which for all but
the credential-scan rule check is nothing.

`just fmt` formats the repository's Python files.

With `direnv` installed, `direnv allow` loads the ESPN test-league credentials
below on arrival in the repository. It does nothing else.

### What still needs Nix

The deployed host, and nothing above it. `just nix-check` evaluates that
configuration and checks the formatting of the files carrying it, and it is a
separate job in CI so the checks above run without Nix at all. Bare `nix fmt` is
what repairs a formatting failure there, since `just fmt` is Python only. The Determinate installer enables
flakes; the upstream installer needs `experimental-features = nix-command
flakes` in `nix.conf`.

The pinned OpenClaw release is still built from Nix too, in a shell of its own
because building the gateway from source takes minutes. `just agent` enters it,
and `nix develop .#openclaw` gives an interactive one.

Provisioning has a shell as well, because Ansible arrives on a second Python
interpreter and a closure to match:

```console
nix develop .#infra
```

`infra/ansible/README.md` carries the worked invocation.

### ESPN test league access

Live ESPN work runs against a test league. Nothing in development or research
connects to a real one, and no capability may depend on a particular league's
configured values. Two test accounts hold teams in the league, one league
commissioner and one ordinary manager.

Credentials come from the environment. They live in one file outside the
repository, at `${XDG_CONFIG_HOME:-$HOME/.config}/agm/test-league.env`, which
`.envrc` sources by absolute path:

```console
export AGM_TEST_LEAGUE_ID=...
export AGM_TEST_MANAGER_SWID=...
export AGM_TEST_MANAGER_ESPN_S2=...
export AGM_TEST_COMMISSIONER_SWID=...
export AGM_TEST_COMMISSIONER_ESPN_S2=...
```

Outside the repository because a gitignored file inside it exists only in the
checkout where it was written. Work happens in one worktree per task, and a
relative path resolves to a file that is not there, exporting empty strings
rather than failing. `direnv` prints a status line when the file is missing;
without `direnv`, source it in the shell that runs the work.

`SWID` and `espn_s2` are browser cookies. Sign in as the account, open a fantasy
page for the league, and copy both from that session. No published lifetime
exists for them, so work that suddenly fails to authenticate usually needs them
refreshed rather than debugged. The league ID is here so that nothing has to go
looking for it.

**Use the manager credentials unless the work genuinely needs commissioner
rights.** An ordinary manager account cannot rewrite league settings, which is
what keeps a settings-dependent observation from being invalidated by the
session making it. Reads, roster and lineup work, and trade proposals need only
the manager account.

Absent variables mean the access is unavailable, not that it failed. Work
needing live ESPN access stops and says so rather than substituting a real
league.

**Never commit credentials or league data.** Raw ESPN captures and browser
profiles carry account and league identifiers. Keep them in `captures/`, which
is gitignored along with browser profile directories, and write a committed
fixture by hand from what is there rather than committing the capture itself.

A capture saved under some other name is what the credential scanning is for:
`just secrets` reads the whole history, and the pre-commit hook `just install`
enables reads what is staged. The hook carries its own pinned `gitleaks` and
fails rather than passing without one. Issue and pull request text is covered by
no gitignore, so the same care applies when quoting output.

## Where things live

`AGENTS.md` is the entry point: it routes to the durable documents by the kind
of change you are making, and records the traps worth knowing before you start.

`docs/` holds the specifications, `docs/adr/` the decisions and their reasoning,
and `docs/open-questions.md` the questions that are deliberately still open.
