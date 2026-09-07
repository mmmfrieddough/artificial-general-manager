# `uv`, `node`, and `just` are installed by hand; `just install` brings the rest.
# Node has to clear the OpenClaw release's own floor, which `package.json` names.

# List the recipes.
default:
    @just --list

# Install the workspace, the draft harness's dependencies, and the git config.
install:
    git config core.hooksPath .githooks
    git config blame.ignoreRevsFile .git-blame-ignore-revs
    uv sync
    npm install
    npm --prefix tools/espn-draft-harness install
    uv run pre-commit install-hooks

# What CI runs on every change.
check: fmt-check lint types workflows doc-references doc-links catalog parity compaction secrets secret-rules test verify-harness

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

# Fail when the agent's configuration widens its capability surface.
catalog:
    uv run python tools/check-agent-catalog/check.py

# Fail when the reference reads a source the agent has no tool to read.
parity:
    uv run python tools/check-reference-parity/check.py

# Fail when the agent's configuration stops compacting at the turn boundary.
compaction:
    node tools/check-compaction-threshold/check.mjs

# Scan the whole history for credentials, not only the change in front of it.
secrets:
    uv run pre-commit run --all-files --hook-stage manual gitleaks-history

# Fail when the scan's own rules stop matching this project's credentials.
secret-rules:
    uv run pre-commit run --all-files --hook-stage manual gitleaks-rules

# Rewrite the mechanics modules the workspace installs, from the canonical
# source. The test suite fails when they are stale, so this is what fixes it.
mechanics:
    node openclaw/plugin/mechanics.mjs openclaw/workspace/mechanics

# The Python test suite, across every workspace member.
test:
    uv run pytest

# The draft harness's fidelity suite against `docs/research/espn-draft-api.md`.
verify-harness:
    npm --prefix tools/espn-draft-harness run verify

agm_secrets := env('XDG_CONFIG_HOME', home_directory() / '.config') / 'agm' / 'secrets.env'

# Per checkout. The ESPN profile and credentials stay shared.
agm_run := justfile_directory() / '.run'
agm_workspace := agm_run / 'workspace'
agm_state_db := agm_run / 'state.sqlite3'
agm_observations_db := agm_run / 'observations.sqlite3'

# `openclaw.json` names its MCP servers as bare commands, whose console scripts
# live in `.venv/bin`. `OPENCLAW_NIX_MODE` is what stops the release rewriting
# the tracked configuration in place, and the deployed unit sets it for the same
# reason.
# Run the agent from this checkout.
agent:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -f "{{ agm_secrets }}" ]; then
        set -a
        . "{{ agm_secrets }}"
        set +a
    fi
    : "${AGM_OWNER_TELEGRAM_ID:?not found in {{ agm_secrets }}; README.md says what goes in it}"
    : "${OPENCLAW_GATEWAY_TOKEN:?not found in {{ agm_secrets }}; README.md says what goes in it}"
    infra/host/assemble-workspace.sh openclaw/workspace openclaw/memory-seed "{{ agm_workspace }}"
    # Repeated per server: an MCP child inherits none of this recipe's exports.
    cat >openclaw/config/installation.json <<EOF
    {
      "agents": { "defaults": { "workspace": "{{ agm_workspace }}" } },
      "plugins": { "load": { "paths": ["{{ justfile_directory() }}/openclaw/plugin"] } },
      "channels": { "telegram": { "allowFrom": ["$AGM_OWNER_TELEGRAM_ID"] } },
      "mcp": { "servers": {
        "espn-fantasy": { "env": {
          "AGM_ESPN_WRITE_MODE": "${AGM_ESPN_WRITE_MODE:-disabled}",
          "AGM_STATE_DB": "{{ agm_state_db }}",
          "AGM_OBSERVATIONS_DB": "{{ agm_observations_db }}"
        } },
        "fantasy-tools": { "env": {
          "AGM_STATE_DB": "{{ agm_state_db }}",
          "AGM_OBSERVATIONS_DB": "{{ agm_observations_db }}"
        } },
        "fantasy-data": { "env": {
          "AGM_STATE_DB": "{{ agm_state_db }}",
          "AGM_OBSERVATIONS_DB": "{{ agm_observations_db }}"
        } }
      } }
    }
    EOF
    export OPENCLAW_CONFIG_PATH="{{ justfile_directory() }}/openclaw/config/openclaw.json"
    export OPENCLAW_STATE_DIR="{{ agm_run }}/openclaw"
    export OPENCLAW_NIX_MODE=1
    export PATH="{{ justfile_directory() }}/.venv/bin:$PATH"
    exec npx openclaw gateway run
