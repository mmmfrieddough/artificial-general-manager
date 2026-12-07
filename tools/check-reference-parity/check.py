#!/usr/bin/env python3
"""Fail when the reference reads a source no agent-facing adapter reads.

The gap is silent: the assembly imports, the block renders, and the turn
succeeds whether or not the agent could have asked for the fact. The README
carries why that matters.
"""

import ast
import sys
from collections.abc import Sequence
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent.parent

# The whole package rather than the module that assembles today, so a read
# moved into a sibling stays covered instead of dropping out silently. The season
# model's stages live in a shared package, which binds leagues with a read no
# adapter needs, so only their module is added.
REFERENCE = (
    REPOSITORY / "packages/fantasy-reference/src/fantasy_reference",
    REPOSITORY / "packages/fantasy-state/src/fantasy_state/season_model.py",
)

ADAPTERS = (
    REPOSITORY / "packages/espn-fantasy-mcp/src/espn_fantasy_mcp",
    REPOSITORY / "packages/fantasy-data-mcp/src/fantasy_data_mcp",
    REPOSITORY / "packages/fantasy-tools-mcp/src/fantasy_tools_mcp",
)

SOURCES = ("espn_fantasy", "fantasy_data")
"""The packages holding the application operations the two sides share."""


def _imported(tree: ast.Module) -> dict[str, str]:
    """The source reads a module imported, keyed by the name it calls them
    under, so an aliased import is still compared under its exported name.

    Both packages export parsers, models and reads through one import, and the
    `read_` prefix is what separates the third from the other two.
    """
    reads: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        if node.module.split(".")[0] not in SOURCES:
            continue
        for alias in node.names:
            if alias.name.startswith("read_"):
                reads[alias.asname or alias.name] = alias.name
    return reads


def _called(tree: ast.Module) -> set[str]:
    return {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }


def _source_reads(path: Path) -> set[str]:
    """The source operations this module actually calls, by exported name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called = _called(tree)
    return {exported for local, exported in _imported(tree).items() if local in called}


def _package_reads(package: Path) -> set[str]:
    """The source operations a package calls, across every module in it, or
    one module's."""
    if package.is_file():
        return _source_reads(package)
    reads: set[str] = set()
    for module in sorted(package.rglob("*.py")):
        reads |= _source_reads(module)
    return reads


def _packages(
    arguments: Sequence[str],
) -> tuple[Sequence[Path], Sequence[Path]] | None:
    """The reference's packages and the adapters, defaulting to this
    repository's."""
    if not arguments:
        return REFERENCE, ADAPTERS
    if len(arguments) < 2:
        print("Usage: check.py [REFERENCE_PACKAGE ADAPTER_PACKAGE ...]")
        return None
    given = [Path(argument).resolve() for argument in arguments]
    return given[:1], given[1:]


def main() -> int:
    given = _packages(sys.argv[1:])
    if given is None:
        return 2
    reference, adapters = given

    for path in (*reference, *adapters):
        if not path.exists():
            print(f"No such package: {path}")
            return 2

    assembled: set[str] = set()
    for package in reference:
        reads = _package_reads(package)
        if not reads:
            # Passing on an empty set would report parity for a reference this
            # check can no longer read at all.
            print(f"No source reads found under {package}, so parity says nothing.")
            return 2
        assembled |= reads

    retrievable: set[str] = set()
    for adapter in adapters:
        retrievable |= _package_reads(adapter)

    missing = sorted(assembled - retrievable)
    if not missing:
        return 0

    print("The reference reads sources the agent has no tool to read.\n")
    for read in missing:
        print(
            f"  {read}: assembled into the reference and read by no MCP adapter, "
            "so a turn that finds it stale has nothing to ask with"
        )
    print(f"\n{len(missing)} unretrievable read(s) found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
