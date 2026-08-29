#!/usr/bin/env python3
"""Report the pinned nix-openclaw release and the latest one published.

Renovate cannot move this pin. Its nix manager emits a directly updatable
dependency only for a flake input carrying a `rev`; an input pinned to a tag
gets a locked version instead and falls to lock file maintenance, which runs
`nix flake update` and cannot move an immutable tag.

Reporting rather than upgrading, because moving this pin is not a routine bump:
the dated observations under `docs/research/` were taken against the pinned
build, so a new release needs revalidation. `flake.nix` is read rather than
`flake.lock` because nix re-locks an input whose declared reference changed,
which makes the declaration the authority and the lock a consequence.
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

FLAKE = Path(__file__).resolve().parent.parent.parent / "flake.nix"

# `nix-openclaw.url = "github:openclaw/nix-openclaw/v2026.7.1";`
PIN = re.compile(r'nix-openclaw\.url\s*=\s*"github:([^/"]+)/([^/"]+)/([^"\n]+)"')


def _pinned() -> tuple[str, str, str]:
    match = PIN.search(FLAKE.read_text(encoding="utf-8"))
    if match is None:
        raise LookupError(f"No nix-openclaw github pin in {FLAKE}")
    return match.group(1), match.group(2), match.group(3)


def _latest(owner: str, repo: str) -> str:
    headers = {"Accept": "application/vnd.github+json"}
    # Unauthenticated requests share one hourly budget per address, which on a
    # hosted runner means sharing it with strangers.
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # The latest release rather than the newest tag: a mirrored release tag is
    # published once nix-openclaw's own continuous integration passes, and the
    # repository also carries pre-calendar-version tags that sort unhelpfully.
    request = urllib.request.Request(
        f"https://api.github.com/repos/{owner}/{repo}/releases/latest",
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.load(response)

    tag = str(release.get("tag_name") or "")
    # A tag is written in another repository and is printed here as one line of
    # a key/value stream, so a newline in it would forge a second key.
    if not tag or "\n" in tag or "\r" in tag:
        raise LookupError(f"The latest {owner}/{repo} release carries no usable tag")
    return tag


def main() -> int:
    owner, repo, pinned = _pinned()
    latest = _latest(owner, repo)

    print(f"pinned={pinned}")
    print(f"latest={latest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
