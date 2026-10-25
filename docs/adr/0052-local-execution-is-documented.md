# ADR 0052: Local execution is a documented way to run the installation

**Status:** Accepted; amended by ADR 0083, which withdraws the ranking of the
deployed host as the real installation; amends ADR 0042; rewrites `NFR-OPS-011`,
`docs/architecture.md` §9.5 and its §12 item 30, and the local-run text in
[docs/roadmap.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/roadmap.md) §2 and `README.md`; removes a `docs/product-spec.md` §7
non-goal and the same claim from `docs/testing-strategy.md` §1 and
`OQ-PUBLISH-01`  
**Date:** August 29, 2026  
**Amends:** ADR 0042 (the local run's support status and the obligations
attached to it)

## Context

ADR 0042 made the agent's configuration portable, and in the same decision
wrote the local run down as deliberately unsupported, attaching a list of
obligations it does not acquire: compatibility, support, testing, packaging,
and secret storage.

That disclaimer was aimed at something else, and ADR 0042's own rejected
alternatives say so: "Supporting other installations properly ... That is the
framework ADR 0002 declined to become, and the obligation is what was declined
rather than the possibility." ADR 0002 declined an obligation to other people.
The decision then applied it to the owner's own local run, which is not the
same subject.

What was meant is a priority. The deployed host is the real installation, so
the local path stays small. That says where effort goes. The recorded version
says who is owed what, and a support status reads as a prohibition where a
priority reads as guidance. Nothing else in the local path's design pushed
back on it, so the disclaimer became the design: the issue that built the local
run delivered a `just` target and a README section stating that the path is
unsupported, and did not deliver what the path needs in order to start.

The language then reached six current-state documents. Each restatement is read
as a rule by whoever arrives at it, and none of them carries the reasoning that
would let a reader see it was about someone else's installation.

## Decision

**Local execution is a documented way to run the installation, kept small
because the deployed host is the real one.**

It is invoked with one command, against instructions the repository carries.
What it needs in order to start is part of that rather than left to be
rediscovered: the assembled workspace, the installation values, and the
locations the secrets are read from.

ADR 0042's spine is unchanged, and it is what makes this possible at all: one
configuration, one application code path, and differences between local and
deployed carried as environment values only. A second configuration, or a
local-only branch in application code, stays out of scope and remains the
signal that the arrangement needs revisiting rather than extending.

Small is the priority rather than a support status. Where local and deployed
can share a mechanism they share it, and where the host's version rests on
privilege the local one has not got, the local path does without rather than
growing a second implementation. Entry points resolve through `PATH` on both,
so which directory supplies them is an environment value like any other. Not
built for it: always-on operation, and any detection of a local run held
concurrently with a deployed one.

**The support-status language comes out of the durable documents**, including
where it is stated about the project rather than about the local path. It is a
disposition that guides what gets planned, not a rule that governs a change.
ADR 0002 holds the reasoning as history, which is where a reader who wants it
should find it, and stating it in the current-state documents is what allowed
it to be applied to a case it was never about.

## Consequences

- `NFR-OPS-011` keeps the portable configuration, path independence, external
  installation values, one configuration and one code path, and the distinct
  Telegram bot a concurrent local run requires. It loses the unsupported clause
  and the list of obligations, and gains the requirement that the local run is
  invocable from documented instructions.
- `docs/product-spec.md` §7 loses the bullet declining support for other
  installations. The changelog non-goal beside it keeps its own reason, which
  is that `main` is deployed by a manual workflow.
- The priority moves to [docs/roadmap.md](https://github.com/mmmfrieddough/artificial-general-manager/blob/5cce37ea3886821e264c7babafd9f9f3e0551f34/docs/roadmap.md), where a statement about where effort
  goes belongs, and stops being restated elsewhere. `docs/architecture.md`
  §9.5 and §12 item 30 and the `README.md` section describe the local run as
  what it is rather than as a path with a caveat attached.
- The same claim goes from `docs/testing-strategy.md` §1, which sized
  verification against it, and from `OQ-PUBLISH-01`, which restated it. The
  testing argument stands on one deployed installation and one user without
  it.
- The local path gains what it needs to run and nothing beyond it. That work is
  its own issue rather than part of this record.
- A reader arriving at ADR 0042 learns from its status line that this changed,
  which is the edge that stops the removed language being restored by someone
  reading only the older record.
- Nothing about the deployed host changes. It remains the real installation and
  the only one the project builds toward.

## Alternatives rejected

- **Editing ADR 0042 in place.** Records here are history and are amended by
  later ones rather than rewritten, and a reader who arrives at the older
  record would have no way to learn that its decision no longer holds.
- **Leaving the language and improving the local path anyway.** The documents
  would then contradict the work, and the next reader would have to guess which
  one is current. The propagation this record repairs is what that looks like.
- **Keeping the disposition somewhere less prominent rather than removing it.**
  Prominence is not the defect. A disposition written as a requirement is
  applied as one wherever it is found, and the reasoning that bounds it lives in
  ADR 0002 already.
