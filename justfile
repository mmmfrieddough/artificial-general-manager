# Every recipe runs inside the development shell: `nix develop`, `direnv allow`,
# or `nix develop --command just <recipe>`. CI runs these same recipes.

# List the recipes.
default:
    @just --list

# Install the workspace, the draft harness's dependencies, and the git config.
install:
    git config core.hooksPath .githooks
    git config blame.ignoreRevsFile .git-blame-ignore-revs
    uv sync
    npm --prefix tools/espn-draft-harness install

# What CI runs on every change.
check: fmt-check lint types host workflows doc-references doc-links catalog secrets test verify-harness

# Format the repository's Nix and Python files.
fmt:
    nix fmt

# Format the Nix and Python files, then fail if that changed one.
fmt-check:
    nix fmt -- --ci

# Instantiated rather than built, which needs an x86_64-linux builder.
# Fail when the deployed host configuration does not evaluate.
host:
    nix eval --raw .#nixosConfigurations.agm.config.system.build.toplevel.drvPath

# Lint the Python code.
lint:
    ruff check

# Type-check the Python code.
types:
    mypy

# Lint the workflows that hold deploy credentials.
workflows:
    actionlint
    zizmor --offline .github/workflows

# Fail when code or shipped prose cites a planning document.
doc-references:
    python3 tools/check-doc-references/check.py

# Fail when a documentation cross-reference points at nothing.
doc-links:
    python3 tools/check-doc-links/check.py

# Fail when the agent's configuration widens its model-visible tool catalog.
catalog:
    python3 tools/check-agent-catalog/check.py

# `-m` is load-bearing: git emits no diff for a merge commit without it, so a
# credential written into a conflict resolution goes unscanned.
# Scan the whole history for credentials, not only the change in front of it.
secrets:
    gitleaks git --redact --no-banner --log-opts="-m" .

# The Python test suite, across every workspace member.
test:
    uv run pytest

# The draft harness's fidelity suite against `docs/research/espn-draft-api.md`.
verify-harness:
    npm --prefix tools/espn-draft-harness run verify

# `openclaw.json` names its MCP servers as bare commands, whose console scripts
# live in `.venv/bin`. `OPENCLAW_STATE_DIR` stays unset so this run reads the
# auth profile `openclaw models auth login` wrote to the default location.
# Run the agent from this checkout, which is unsupported.
agent:
    OPENCLAW_CONFIG_PATH="{{ justfile_directory() }}/openclaw/config/openclaw.json" \
    PATH="{{ justfile_directory() }}/.venv/bin:$PATH" \
    nix develop .#openclaw --command openclaw gateway run
