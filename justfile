# Every recipe runs inside the development shell: `nix develop`, `direnv allow`,
# or `nix develop --command just <recipe>`. CI runs these same recipes.

# List the recipes.
default:
    @just --list

# Install the workspace and the draft harness's dependencies.
install:
    uv sync
    npm --prefix tools/espn-draft-harness install

# What CI runs on every change.
check: fmt-check doc-references test verify-harness

# Format the repository's Nix files.
fmt:
    nix fmt

# Format the Nix files, then fail if that changed one.
fmt-check:
    nix fmt -- --ci

# Fail when code or shipped prose cites a planning document.
doc-references:
    python3 tools/check-doc-references/check.py

# The Python test suite, across every workspace member.
test:
    uv run pytest

# The draft harness's fidelity suite against `docs/research/espn-draft-api.md`.
verify-harness:
    npm --prefix tools/espn-draft-harness run verify
