# `uv`, `node`, and `just` are installed by hand; `just install` brings the rest.

# List the recipes.
default:
    @just --list

# Install the workspace, the draft harness's dependencies, and the git config.
install:
    git config core.hooksPath .githooks
    git config blame.ignoreRevsFile .git-blame-ignore-revs
    uv sync
    npm --prefix tools/espn-draft-harness install
    uv run pre-commit install-hooks

# Everything a change needs that does not need Nix.
check: fmt-check lint types workflows doc-references doc-links catalog secrets secret-rules test verify-harness

# Format the Python files.
fmt:
    uv run ruff format

# Format the Python files, then fail if that changed one.
fmt-check:
    uv run ruff format --check

# Lint the Python code.
lint:
    uv run ruff check

# Type-check the Python code.
types:
    uv run mypy

# Lint the workflows that hold deploy credentials.
workflows:
    uv run pre-commit run --all-files actionlint
    uv run zizmor --offline .github/workflows

# Fail when code or shipped prose cites a planning document.
doc-references:
    uv run python tools/check-doc-references/check.py

# Fail when a documentation cross-reference points at nothing.
doc-links:
    uv run python tools/check-doc-links/check.py

# Fail when the agent's configuration widens its model-visible tool catalog.
catalog:
    uv run python tools/check-agent-catalog/check.py

# Scan the whole history for credentials, not only the change in front of it.
secrets:
    uv run pre-commit run --all-files --hook-stage manual gitleaks-history

# Fail when the scan's own rules stop matching this project's credentials.
secret-rules:
    uv run pre-commit run --all-files --hook-stage manual gitleaks-rules

# The Python test suite, across every workspace member.
test:
    uv run pytest

# The draft harness's fidelity suite against `docs/research/espn-draft-api.md`.
verify-harness:
    npm --prefix tools/espn-draft-harness run verify

# Instantiated rather than built, which needs an x86_64-linux builder.
# Fail when the deployed host configuration does not evaluate or format.
nix-check:
    nix fmt -- --ci
    nix eval --raw .#nixosConfigurations.agm.config.system.build.toplevel.drvPath

# `openclaw.json` names its MCP servers as bare commands, whose console scripts
# live in `.venv/bin`. `OPENCLAW_STATE_DIR` stays unset so this run reads the
# auth profile `openclaw models auth login` wrote to the default location.
# Run the agent from this checkout.
agent:
    OPENCLAW_CONFIG_PATH="{{ justfile_directory() }}/openclaw/config/openclaw.json" \
    PATH="{{ justfile_directory() }}/.venv/bin:$PATH" \
    nix develop .#openclaw --command openclaw gateway run
