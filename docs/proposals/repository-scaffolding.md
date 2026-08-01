# Proposal: Repository Scaffolding and Development Toolchain

**Status:** Proposed — not yet applied
**Date:** August 1, 2026
**Scope:** Idea 2 of the post-decomposition feature discussion
**Anticipated targets:** new ADR, `docs/product-spec.md`,
`docs/architecture.md`, `docs/testing-strategy.md`,
`docs/open-questions.md`, `docs/roadmap.md`

This document records the discussion and the reasoning behind each decision.
Nothing here is authoritative until applied to the living documents through
the change report.

## 0. Problem and expected behavior

The repository currently contains documentation, a `LICENSE`, a two-line
`README.md`, and an unmodified GitHub Python `.gitignore` template. Before
implementation begins it should be laid out so that the full development
process — building, checking, reviewing, deploying, and eventually
publishing — is idiomatic and low-friction, and so that the structural rules
the architecture already declares are not silently violated on the first day
of coding.

The governing filter is the one `docs/repository-maintenance.md` already
applies to itself: adopt a practice when it prevents a concrete,
project-specific failure, not because it is good engineering hygiene in
general. Every check is permanent maintenance surface on a personal project
with one maintainer.

Research inputs were the root layouts of maintained exemplars across the axes
this project actually occupies — `astral-sh/uv`, `astral-sh/ruff`,
`pydantic/pydantic`, `modelcontextprotocol/python-sdk`, `simonw/datasette`,
`nix-community/home-manager`, and `numtide/treefmt-nix` — plus current
guidance on uv workspaces, uv2nix, GitHub Actions supply-chain hardening, and
the AGENTS.md convention.

## 1. Decisions

### D-01 — Task automation is `just`

Adopt a root `justfile`. This resolves `OQ-REPO-01`.

The repository has no compile dependency graph and no incremental-build
requirement; every root task is a named command. That is precisely the case
where `make`'s file-target semantics and tab sensitivity are cost without
benefit. `just --list` is self-documenting, which matters for a project the
owner may return to after a multi-month gap. `datasette` and `home-manager`
both ship Justfiles for exactly this role.

One consequence is deliberate: a single `just check` target becomes the
canonical entry point for the whole check suite. `docs/testing-strategy.md`
§7 already instructs implementing agents to run the narrowest relevant checks
first and report exactly which ran; a single documented aggregate plus
narrower named targets gives that instruction something concrete to name.

### D-02 — Python toolchain: uv workspace, ruff, mypy, pytest, hypothesis

- **uv workspace with a virtual root.** The root `pyproject.toml` carries only
  workspace configuration and omits the `[project]` table entirely, because
  the root is never imported or run. One `uv.lock` at the root; each member
  keeps its own `pyproject.toml`. This matches the layout already declared in
  `docs/architecture.md` §4.3 and the technical constraint in §12.
- **ruff** for both lint and format. Single tool, single config section,
  replaces the black/isort/flake8 stack.
- **mypy** as the type gate, scoped to public and cross-package interfaces as
  `docs/testing-strategy.md` §2.1 already requires — not repo-wide strictness.
- **pytest** plus **hypothesis**. Hypothesis is not speculative here:
  `docs/testing-strategy.md` §2.2 already requires property-based invariants
  for `fantasy-engine` (no duplicate player, slot eligibility, locked-player
  preservation, stable fingerprints, optimizer output within the legal set)
  and comparison against an exhaustive oracle for small rosters.
- **prek** or **pre-commit** for local hooks, configured to run the same
  commands CI runs. The hook set stays small and non-surprising; auto-fixing
  hooks that rewrite files underneath an implementing agent are avoided in
  favor of failing with a message.

On mypy versus `ty`: `ty` is faster and shares a vendor with ruff and uv, but
its maturity is not verifiable from within this project's current evidence.
Both read `pyproject.toml`, so substitution later is a configuration change on
a check that runs in seconds either way. Taking the conservative option now
costs nothing and defers no work.

### D-03 — Structural rules are written guidance, with two automated exceptions

`docs/architecture.md` §4.1 declares a required dependency direction and
`NFR-MNT-013` forbids MCP as the internal service-to-service protocol. A uv
workspace enforces neither — every member is importable from every other by
default, and ADR 0002 already notes in its consequences that "package
dependency rules are still required."

Full layered enforcement is rejected as disproportionate. Two **forbidden**
`import-linter` contracts are adopted instead, because both are
security-adjacent rather than stylistic:

1. `fantasy-events` and `fantasy-reference` must not import any `*_mcp`
   package. This is `NFR-MNT-013` and `FR-CONTEXT-019` stated as code.
2. `fantasy-engine` and `fantasy-tools-mcp` must not import `espn-fantasy` or
   `fantasy-data`. This is `docs/architecture.md` §3.5 and `NFR-SEC-004`:
   Fantasy Tools performs no source reads and holds no credentials.

Together these are roughly a dozen lines of configuration and one command.
Everything else about dependency direction — layering intent, wire-detail
containment, where normalization belongs — goes into the root `AGENTS.md` as
prose for maintainers and implementing agents to follow.

The general principle: automate a structural rule only where violating it
would move credentials or provider wire details across a boundary the security
model depends on.

### D-04 — Documentation checking narrows to offline relative links

An earlier proposal in this discussion would have added a validator for the
cross-document identifier graph (`FR-*`, `NFR-*`, `OQ-*`, `AS-*`, `STR-*`,
ADR links) plus external URL checking. The identifier validator and external
URL checking are both **withdrawn** as overkill for a single-maintainer
repository: the identifier graph is dense but stable, and external URL
checking produces recurring failures caused by other people's websites rather
than by anything in this repository.

**Retained:** `lychee --offline`, which validates only relative file links
between documents and ignores external URLs entirely. It costs one CI line
and no ongoing maintenance, and it catches the one realistic failure —
renaming or moving a document and breaking the references to it. With sixty
documents that cross-reference each other heavily, that failure is likely
rather than hypothetical.

Consequence for the living documents: `docs/testing-strategy.md` §2.1
currently lists "documentation link/reference checking" as a required static
check. That bullet is **narrowed** to relative-link checking rather than
removed, so the requirement continues to describe something that is actually
implemented.

### D-05 — Python dependencies enter the Nix closure via `uv.lock` (uv2nix)

`docs/architecture.md` §9.3 currently says NixOS manages a "packaged or
checked-out monorepo release," which is genuinely undecided. It needs
deciding, because it is load-bearing for `NFR-OPS-003`.

**Decision:** Python dependencies are built into the Nix closure from
`uv.lock`, with **uv2nix / pyproject-nix** as the implementation. No package
installation occurs at activation time on the host.

This follows from a commitment already made rather than from a fresh
preference. ADR 0031 selects `nixos-rebuild switch --target-host`, where Nix
is the state. That leaves three candidates:

- **`uv sync --frozen` at deploy.** Simplest to write, but it puts network
  access and continued PyPI availability on the critical path of a rebuild
  that ADR 0031 explicitly expects may happen months later. That weakens
  `NFR-OPS-003`'s guarantee — described there as load-bearing rather than
  theoretical — from "Git plus externally held secrets" to "Git, secrets, and
  a healthy package index." It also fights the declarative model by requiring
  an impure activation step.
- **Hand-packaging through nixpkgs.** Loses `uv.lock` fidelity and requires
  packaging nine local members plus every third-party dependency not already
  in nixpkgs. Strictly more work than uv2nix, not less.
- **uv2nix.** Reproducible from the same lockfile the developer environment
  uses, no network at build or activation, one additional flake input.

Under a simplicity criterion the choice depends on which cost is being
minimized. `uv sync` is simplest to write once; uv2nix is simplest to operate
across infrequent rebuilds separated by months. Given how the deployment is
actually used, the second is the one that matters.

Two riders:

- uv2nix is not needed until the host-packaging portion of delivery step 2.
  All first-slice development happens in the `nix develop` shell with plain
  `uv`, so this decision does not gate early work.
- Whether uv2nix handles this workspace shape cleanly — nine members, MCP
  console-script entry points, the `nix-openclaw` integration — is unverified.
  This is recorded as a new assumption (`AS-NIX-01`) rather than asserted, in
  the same way ADR 0031 records the OpenAI credential-portability unknown.

This warrants a new ADR: it is a durable choice with real alternatives and
consequences, unlike the tool selections above, which the ADR README
explicitly excludes from ADR scope.

### D-06 — One reproducible developer environment through the flake

`flake.nix` and `flake.lock` are committed. The flake provides:

- a `devShell` carrying the entire toolchain — Python, uv, ruff, mypy, just,
  ansible-lint, actionlint, zizmor, gitleaks, lychee — so `nix develop` yields
  the same environment CI uses and there is no separate "install these tools"
  ritual;
- `treefmt-nix` wired into `nix flake check`, giving one formatting entry
  point across a deliberately polyglot tree (Python, Nix, YAML, Markdown,
  shell, JSON5);
- the NixOS configuration for the host.

`.envrc` containing `use flake` is committed and `.direnv/` ignored. The
current `.gitignore` has this backwards (see D-09).

This removes any need for a devcontainer, which is consequently backlogged
rather than adopted.

### D-07 — CI supply-chain integrity joins the security model

This is the finding that most changes the shape of the security section, and
it is specific to this project rather than generic.

ADR 0031 places the Hetzner API token, the deploy SSH private key, the
Telegram bot token, and the OpenAI credential in GitHub secrets, and gives the
deploy workflow the ability to reach the host. A workflow-injection or
compromised-action path therefore reaches the entire deployment. `NFR-SEC-005`
and `NFR-SEC-006` cover secrets-not-in-repository and log redaction; nothing
currently covers the workflows that hold and use those secrets.

Adopted:

- **zizmor** on all workflow files — the Actions security linter, targeting
  template injection, dangerous triggers, and unpinned uses. Both `ruff` and
  `modelcontextprotocol/python-sdk` run it.
- **actionlint** for workflow correctness.
- **Actions pinned to full commit SHAs** with a version comment, so tag
  mutation cannot alter a running workflow.
- **Least-privilege `permissions:`** declared per job.
- **gitleaks** in CI and as a local hook.

There is a direct tie to an existing requirement.
`docs/testing-strategy.md` §2.3 states that live ESPN contract probes require
protected credentials and "must never run in untrusted pull-request
contexts." Misuse of `pull_request_target` is exactly the class zizmor
detects. With a solo repository there are no untrusted pull requests today,
but the rule is written to survive publication.

OpenSSF Scorecard is treated as a checklist to read once, not a badge to
chase. Score-driven changes on a one-maintainer repository optimize a metric
rather than a risk.

### D-08 — Dependency automation is Renovate

Renovate rather than Dependabot, for one determining reason: Renovate has a
Nix manager and updates `flake.lock` inputs, uv lockfiles, and GitHub Actions
references in one configuration. Dependabot does not handle Nix, which would
mean running two update mechanisms or updating flake inputs by hand.

Cooldowns (`minimumReleaseAge`) are configured so a freshly published
malicious version is not adopted within hours. Updates arrive as pull requests
and are not auto-merged.

This also keeps dependency currency out of `docs/repository-maintenance.md` —
it becomes automation rather than a recurring human obligation, which is
consistent with that document's stated intent.

### D-09 — Repository hygiene files, and three concrete corrections

Adopted at the root: `.editorconfig`, `.gitattributes`,
`.git-blame-ignore-revs`, and a rewritten `README.md`.

`.git-blame-ignore-revs` must be created **before** the first mass-format
commit, which is why it belongs in the initial scaffolding rather than later.

`README.md` currently reads as two lines for a repository that is
approximately ninety percent specification. It becomes a document map: what
this project is, which documents are authoritative
(`product-spec`, `architecture`, `testing-strategy`, `adr/`, `open-questions`,
`strategy-spec`), which are historical (`original-design`, `design-audit`,
`design-expansion`), how to get a working environment, and how to run checks.
It is the only artifact that orients a reader — or the owner after a long
gap — among sixty files.

Three defects in the current `.gitignore` are corrected:

1. It is the unmodified GitHub Python template and carries Django, Flask,
   Scrapy, Celery, RabbitMQ, ActiveMQ, Streamlit, Marimo, and Abstra entries
   that will never apply here. Trim to what the project actually produces.
2. It is **missing `result` and `result-*`**, the symlinks `nix build`
   creates. Nothing currently ignores them.
3. It ignores `.envrc` and does not ignore `.direnv/`. With Nix plus direnv
   this is inverted: `.envrc` is committed (it contains `use flake`) and
   `.direnv/` is ignored.

### D-10 — Both `AGENTS.md` files are kept, and the hazard is recorded

A root `AGENTS.md` (maintainer and coding-agent instructions, the convention
`uv`, `ruff`, and `modelcontextprotocol/python-sdk` all follow) will sit
alongside `openclaw/workspace/AGENTS.md` (the deployed fantasy agent's
immutable operating contract under `FR-SKILL-012`).

Both names are retained; the ecosystem convention for the root file is strong
enough that renaming it would cost more than the collision does. A pointer
`CLAUDE.md` accompanies it.

The hazard is real and must be stated explicitly rather than left implicit:
two identically named files, different audiences, different trust levels, one
of which is repository-controlled content the deployed agent must never
modify (`FR-SKILL-013`, `NFR-SEC-011`). A careless edit to the wrong path is
security-relevant, not cosmetic. This belongs in `docs/architecture.md` §3.7
and in the root file's own opening lines.

### D-11 — Publication after scaffolding, before the first fixture

The repository goes public once the general repository layout is in place.
This narrows `OQ-PUBLISH-01` without closing it; the separate question of
extracting or publishing `espn-fantasy` as its own package remains open and
is deferred by ADR 0002 until an external consumer exists.

The ordering matters more than the timing. Sanitized ESPN fixtures captured
from the owner's real private league arrive around delivery steps 1–2. Going
public **before** the first fixture is committed means every fixture is
authored under public-repository discipline from the start and there is no
history to audit. Going public afterward means reviewing committed captures of
a real league for residual identifying content, with no undo for anything
missed.

Two preconditions follow: gitleaks and the fixture sanitizer must exist before
the first fixture lands, and `SECURITY.md` is written during scaffolding
rather than at publication. The project has a genuine disclosure surface — ESPN
credential handling through Telegram — so the file is not ceremonial.

The current eight commits are documentation authored by the owner, so no
history review is needed today.

### D-12 — Classification of everything else

**Initial release** (delivery step 2, "Monorepo, fixtures, CI, and package
boundaries"): everything in D-01 through D-11, plus the CI workflow itself —
format, lint, typecheck, test, `nix flake check`, ansible-lint, actionlint,
zizmor, gitleaks.

**Planned future work, at or shortly before publication:**
`CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, issue and pull-request templates, a
published documentation site. ADR 0002 is explicit that no compatibility is
owed to other users; these are publication artifacts, not development ones.

**Speculative backlog:** OpenSSF Scorecard and Best Practices badges,
conventional-commit enforcement and semantic release, PyPI publication of
`espn-fantasy` (deferred by ADR 0002 until an external consumer exists),
a coverage service, a devcontainer (superseded by D-06).

**Rejected:**

- `CHANGELOG.md` and release versioning. One installation, no consumers,
  deployed from `main` by manual workflow under ADR 0031. Git history is the
  changelog; a maintained one would have no reader.
- `CODEOWNERS`. One owner.
- Branch protection requiring human review. There is no second human.
  Required *status checks* on `main` remain worthwhile; required *reviews* do
  not.

### D-13 — Nothing here enters `docs/repository-maintenance.md`

That document states its own admission test: a recurring task is added only
when a concrete artifact predictably becomes stale and a project-specific
procedure prevents meaningful failure, and generic engineering reminders are
excluded by name.

Dependency currency is automated by D-08. Toolchain currency is automated by
the same mechanism through `flake.lock`. Neither becomes a checklist entry.
`RM-01` and `RM-02` remain the only entries.

## 2. Verification items

| Item | Why | When |
|---|---|---|
| uv2nix handles this workspace shape — nine members, MCP console-script entry points | Governs D-05; the fallback is materially worse | Before host packaging (delivery step 2) |
| `nix-openclaw` integration coexists with uv2nix-built packages | Both configure the same host; interaction is unverified | At version pin, alongside `OQ-OPENCLAW-01` |
| `ty` maturity | Would allow retiring mypy for a faster same-vendor checker | Revisit opportunistically; no deadline |

On uv2nix specifically: the risk is not that it fails outright but that the
workspace's console-script entry points, which NixOS must reference in the
stdio MCP command definitions under `NFR-OPS-008`, need shape adjustments to
build cleanly. If uv2nix proves unworkable, the fallback is building the
environment in CI and shipping it as a closure — which reintroduces a build
artifact to transfer and should be treated as a real regression rather than an
equivalent option.

## 3. Anticipated living-document impact

Recorded for the change report; not yet applied.

**ADRs**

- **New ADR** — Python dependencies enter the Nix closure from `uv.lock`
  (D-05). Alternatives: `uv sync` at deploy, hand-packaging through nixpkgs.
  Consequences include the unverified uv2nix workspace-shape assumption.
- `ADR 0002` — consequence "package dependency rules are still required" is
  now partially satisfied by D-03; may warrant a sentence noting which rules
  are automated and which are prose.

**`docs/product-spec.md`**

- §6.2 — add a requirement covering CI supply-chain integrity for the
  workflows holding deployment secrets (D-07), adjacent to `NFR-SEC-005`.
- §6.3 — `NFR-MNT-001`/`NFR-MNT-006` are unaffected in substance; the uv
  workspace shape may be worth naming.
- §7 non-goals — consider adding versioned package releases and a maintained
  changelog to the rejected list (D-12).

**`docs/architecture.md`**

- §4.3 — monorepo shape gains the root hygiene files, `.github/`,
  `flake.nix`, and `justfile`; the "justfile or Makefile — unresolved choice"
  line is resolved (D-01).
- §9.3 — "packaged or checked-out monorepo release" resolved to the uv2nix
  closure (D-05).
- §8 — CI supply chain added to the security boundaries (D-07).
- §3.7 — record the two-`AGENTS.md` hazard (D-10).
- §12 — constraint 2 restated with the virtual-root workspace; possibly a new
  constraint for the dependency closure.
- §14 — remove the `just` versus `make` item and the packaging ambiguity.

**`docs/testing-strategy.md`**

- §2.1 — replace "Exact tools are implementation details" with the selected
  tools (D-02); **narrow the documentation link/reference checking bullet** to
  relative-link checking only, dropping the implied identifier and external
  URL coverage (D-04); add the two import contracts (D-03).
- §2.6 — add actionlint, zizmor, SHA-pinning, and workflow permission
  assertions to the infrastructure checks (D-07).
- §6 — the required-checks-by-change-type table gains a row for repository
  and workflow changes.

**`docs/open-questions.md`**

- Close: `OQ-REPO-01` (D-01).
- Narrow: `OQ-PUBLISH-01` — timing decided, `espn-fantasy` extraction still
  open (D-11).
- Add: `AS-NIX-01` — uv2nix handles this workspace shape (D-05).

**`docs/roadmap.md`**

- §2 step 2 — "Monorepo/package skeleton, CI" expands to name the scaffolding
  content and the publication point (D-11, D-12).
- First vertical slice acceptance in `docs/product-spec.md` §8.1 is
  unaffected. None of this changes what the slice must demonstrate.

## 4. Status

No owner decisions remain open on this idea. The unresolved items are the
verification tasks in §2, none of which block applying the decisions to the
living documents: `AS-NIX-01` is recorded as an assumption rather than a
claim, and the `ty` question has no deadline.
