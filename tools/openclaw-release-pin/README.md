# OpenClaw release pin

Reports the nix-openclaw release `flake.nix` pins and the latest one published.

```bash
python3 report.py
```

Python standard library only, and it anchors its own path, so it runs from any
directory. Output is two `key=value` lines, which is what GitHub Actions reads
from a step's output file as well:

```console
$ python3 report.py
pinned=v2026.7.1
latest=v2026.7.1
```

`GITHUB_TOKEN` is sent when the environment carries one. Unauthenticated
requests share a small hourly budget per address, which on a hosted runner
means sharing it with strangers.

It exits 0 once both are known and raises otherwise, so a run that could not
reach an answer fails rather than reporting an unchanged pin. There is no
status for being behind, because being behind is not a fault: the pin may be
held back deliberately, and this tool reports rather than judges.

`.github/workflows/openclaw-release.yml` runs it weekly and files
`issue-body.md` when the two disagree, substituting the two versions for
`__RELEASE__` and `__PIN__`. That body opens with a marker the workflow searches
for before filing, so one issue arrives per release however the issue is
renamed, relabeled, or placed afterwards.

## Why the pin is read from `flake.nix`

Nix re-locks an input whose declared reference has changed and rewrites
`flake.lock` in place, so the declaration is the authority and the lock is a
consequence. A tree where the two disagree repairs itself on the next nix
invocation, which is also why nothing here checks them against each other.

## Why the signal exists at all

Renovate produces no update for this input. Its nix manager emits a directly
updatable dependency only for a flake input carrying a `rev`; a tag gets a
locked version instead and is left to lock file maintenance, which runs `nix
flake update` and cannot move an immutable tag. A dry run says so:

```console
$ renovate --platform=local --dry-run=lookup
INFO: Found no results from datasource that look like a version
      (repository=local, dependency=https://github.com/openclaw/nix-openclaw)
```

A custom manager would not close the gap either. Renovate dispatches
`updateArtifacts` from the manager that produced the update, and a custom
manager has none, so a rewritten `flake.nix` would arrive with a stale
`flake.lock`.

The signal stops there rather than proposing the upgrade, because moving this
pin is not a routine bump. The records under `docs/research/` whose status line
names the pinned release were taken against the pinned build, and a new release
needs them revalidated rather than merged. They are found by that status line
rather than listed here, because a list of them has fallen behind every record
added since.
