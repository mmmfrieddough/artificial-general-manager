#!/usr/bin/env python3
"""Fail when a documentation cross-reference points at nothing.

Markdown here points at other files two ways: a relative link, and a path
written in backticks. The backtick form is the one that rots unseen, because a
routing table of backtick paths reads as prose and a wrong entry survives every
review that did not happen to open the file it names.

Only the two forms are checked. A bare path in running text is indistinguishable
from the tail of an upstream URL, and this repository's research notes quote
plenty of those.
"""

import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

REPOSITORY = Path(__file__).resolve().parent.parent.parent

SKIPPED_DIRECTORIES = {".direnv", ".pytest_cache", ".run", ".venv", "node_modules"}

# Anchored to the opening backtick: an upstream URL quoted as
# `lib/openclaw/docs/channels/telegram.md` carries `docs/` mid-string and is not
# a reference to this repository.
BACKTICK_PATH = re.compile(r"`((?:docs|infra|tools)/[\w./-]*)")

# Left unclosed so that a target followed by a title still matches:
# `[x](a.md "Title")`.
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(\s*<?([^)>\s]+)")


def _is_path(token: str) -> bool:
    """`tools/call` is an MCP method name, not a reference to a file."""
    return token.endswith("/") or "." in token.rpartition("/")[2]


def _markdown_files(repository: Path):
    for path in sorted(repository.rglob("*.md")):
        relative = path.relative_to(repository)
        if not SKIPPED_DIRECTORIES & set(relative.parts):
            yield path, relative.as_posix()


def _dangling(repository: Path, path: Path, relative: str):
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for match in BACKTICK_PATH.finditer(line):
            # A sentence ending inside the span is not part of the path.
            token = match.group(1).rstrip(".")
            if _is_path(token) and not (repository / token).exists():
                yield f"{relative}:{number}: {token}"

        for match in MARKDOWN_LINK.finditer(line):
            target = urlsplit(match.group(1))
            # An anchor alone points inside this file, which nothing here reads.
            if target.scheme or target.netloc or not target.path:
                continue
            base = repository if target.path.startswith("/") else path.parent
            if not (base / target.path.lstrip("/")).exists():
                yield f"{relative}:{number}: {match.group(1)}"


def main() -> int:
    repository = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPOSITORY
    if not repository.is_dir():
        print(f"No such tree: {repository}")
        return 2

    dangling = [
        reference
        for path, relative in _markdown_files(repository)
        for reference in _dangling(repository, path, relative)
    ]

    if not dangling:
        return 0

    print("Documentation references point at files that are not there.\n")
    for reference in dangling:
        print(f"  {reference}")
    print(f"\n{len(dangling)} dangling reference(s) found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
