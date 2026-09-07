#!/usr/bin/env python3
"""Fail when the strategy in every prompt stops covering the canonical contract.

`docs/strategy-spec.md` is the authoring source for the common strategy, and
`knowledge/strategy.md` is the rendering of it the agent actually receives. The
rendering carries no identifiers, so the section titles are the only join
between the two.

A rule dropped from the rendering is silent in both directions. The agent
complies fully with what it was given, so its answers look sound, and the
specification still describes a rule that reaches nobody.

Coverage runs one way. Depth is compared as well as title, since a subsection
standing alone reads as a rule of the same standing as the one it qualifies. A
rendering carrying more than the specification does is the code moving ahead of
a frozen document, which is what that freeze exists to allow.
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent.parent

SPECIFICATION = REPOSITORY / "docs" / "strategy-spec.md"
RENDERING = REPOSITORY / "knowledge" / "strategy.md"

HEADING = re.compile(r"^(#{1,4}) (.+)$")
MAPPED = re.compile(r"^STR-(?:EDGE|PRIN|POL)-\d+ \u2014 (.+)$")

Section = tuple[int, str]


def _headings(text: str) -> Iterator[Section]:
    for line in text.splitlines():
        if heading := HEADING.match(line):
            yield len(heading[1]), heading[2]


def _canonical(text: str) -> list[Section]:
    """A subsection under an entry outside the mapped families belongs to a
    skill, not to the strategy, and is not collected.
    """
    sections: list[Section] = []
    inside = False
    for depth, title in _headings(text):
        mapped = MAPPED.match(title) if depth == 3 else None
        if mapped:
            inside = True
            sections.append((3, mapped[1]))
        elif depth < 4:
            inside = False
        elif inside:
            sections.append((4, title))
    return sections


def _rendered(text: str) -> list[Section]:
    """The rendering groups the entries under `##` headings of its own, which
    carry no canonical material.
    """
    return [(depth, title) for depth, title in _headings(text) if depth > 2]


def _shown(section: Section) -> str:
    depth, title = section
    return f"{'#' * depth} {title}"


def main() -> int:
    given = sys.argv[1:]
    if len(given) not in (0, 2):
        print("usage: check.py [<specification> <rendering>]")
        return 2
    specification, rendering = (
        (Path(given[0]), Path(given[1])) if given else (SPECIFICATION, RENDERING)
    )
    for path in (specification, rendering):
        if not path.is_file():
            print(f"No such file: {path}")
            return 2

    canonical = _canonical(specification.read_text(encoding="utf-8"))
    if not canonical:
        # Reporting coverage against nothing would pass on any rendering at all.
        print(f"No mapped sections found in {specification}, so this says nothing.")
        return 2

    rendered = _rendered(rendering.read_text(encoding="utf-8"))
    missing = [section for section in canonical if section not in rendered]
    if not missing:
        return 0

    print(f"{rendering} does not carry the whole strategy.\n")
    for section in missing:
        print(f"  canonical, and not carried: {_shown(section)}")
    for section in rendered:
        # A retitled section is a miss and an addition, and the pair is what
        # says so.
        if section not in canonical:
            print(f"  carried, and not canonical: {_shown(section)}")
    print(f"\n{len(missing)} section(s) not carried.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
