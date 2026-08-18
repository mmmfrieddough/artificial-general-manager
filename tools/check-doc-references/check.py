#!/usr/bin/env python3
"""Fail when application code or agent-facing prose cites a planning document.

A requirement id, decision-record number, or document path sitting in code is a
pointer the reader has to leave to resolve, and one nothing keeps true: records
get superseded and requirements get renumbered without the citation noticing.
The reason a line exists is durable in a way its citation is not, so the reason
is what belongs there.

In prose that ships to the deployed agent the same citation is worse than
noise. That agent has no path to this repository's documents, so an id it
cannot resolve spends tokens and lends unearned authority.

Traceability belongs in the commit message and the pull request instead, where
a reviewer is already looking and where blame leads from any line.

`tools/` is outside this: a tool is neither imported nor shipped, and it names
the decision record it supplies evidence for, which is a link that runs both
ways by design.
"""

import re
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent.parent

CODE_ROOTS = ("packages", "services", "openclaw", "tests")
PROSE_ROOTS = ("knowledge",)

# Maintainer-facing build inputs: they describe how the shipped artifact is
# generated and are never part of it.
EXCLUDED = (
    "knowledge/espn-mechanics/README.md",
    "knowledge/espn-mechanics/manifest.yaml",
    "knowledge/espn-mechanics/evidence",
)

SKIPPED_DIRECTORIES = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache"}

PLANNING_REFERENCE = re.compile(
    r"\b(?:FR|NFR|OQ)-[A-Z]+-\d+"
    r"|\bSTR-[A-Z]+-[A-Z0-9]+"
    r"|\bRM-\d+"
    r"|\bADR[ -]\d{3,4}"
    r"|\bdocs/[\w./-]*\.(?:md|yaml)"
)

# Claim ids anchor the mechanics handbook's own evidence tables, so they are
# internal references inside `knowledge/` and dangling ones anywhere else.
HANDBOOK_CLAIM = re.compile(r"\b[A-Z]{3,5}-C\d+\b")


def _files(root: str):
    base = REPOSITORY / root
    if not base.exists():
        return
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if SKIPPED_DIRECTORIES & set(path.relative_to(REPOSITORY).parts):
            continue
        relative = path.relative_to(REPOSITORY).as_posix()
        if any(relative.startswith(excluded) for excluded in EXCLUDED):
            continue
        yield path, relative


def _violations(path: Path, relative: str, patterns):
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return
    for number, line in enumerate(text.splitlines(), start=1):
        for pattern in patterns:
            for match in pattern.finditer(line):
                yield f"{relative}:{number}: {match.group()}"


def main() -> int:
    found = []
    for root in CODE_ROOTS:
        for path, relative in _files(root):
            found += _violations(path, relative, (PLANNING_REFERENCE, HANDBOOK_CLAIM))
    for root in PROSE_ROOTS:
        for path, relative in _files(root):
            found += _violations(path, relative, (PLANNING_REFERENCE,))

    if not found:
        return 0

    print("Planning-document references are not allowed here.")
    print("State the reason instead; put the citation in the pull request.\n")
    for violation in found:
        print(f"  {violation}")
    print(f"\n{len(found)} reference(s) found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
