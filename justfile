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
check: fmt-check lint types workflows doc-references doc-links catalog parity strategy compaction secrets secret-rules test verify-harness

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

# Fail when the strategy in every prompt stops covering the canonical contract.
strategy:
    uv run python tools/check-strategy-contract/check.py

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
agm_gateway_token := agm_run / 'gateway-token'
agm_gateway_port := agm_run / 'gateway-port'
agm_gateway_log := agm_run / 'openclaw.log'
agm_config := justfile_directory() / 'openclaw' / 'config' / 'local.json'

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
    # The deployed host keeps the token it settled on or mints its first; this
    # is that rule for a checkout. Per checkout rather than per machine, so two
    # runs cannot reach each other's Gateway.
    mkdir -p "{{ agm_run }}"
    if [ -z "${OPENCLAW_GATEWAY_TOKEN:-}" ]; then
        if [ ! -f "{{ agm_gateway_token }}" ]; then
            (umask 077; openssl rand -hex 24 >"{{ agm_gateway_token }}")
            echo "minted a gateway token in {{ agm_gateway_token }}" >&2
        fi
        export OPENCLAW_GATEWAY_TOKEN="$(cat "{{ agm_gateway_token }}")"
    fi
    # A port per checkout, so two runs never contend for one. The recorded port
    # is kept while it is free, which leaves a restart on the same address.
    port="$(python3 - "{{ agm_gateway_port }}" <<'PORT'
    import socket
    import sys
    from pathlib import Path

    recorded = Path(sys.argv[1])
    candidates = []
    if recorded.exists():
        try:
            candidates.append(int(recorded.read_text().strip()))
        except ValueError:
            pass
    candidates.append(0)
    for candidate in candidates:
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", candidate))
            except OSError:
                continue
            print(probe.getsockname()[1])
            break
    PORT
    )"
    : "${port:?no free port for the gateway}"
    echo "$port" >"{{ agm_gateway_port }}"
    infra/host/assemble-workspace.sh openclaw/workspace openclaw/memory-seed "{{ agm_workspace }}"
    # Repeated per server: an MCP child inherits none of this recipe's exports.
    cat >openclaw/config/installation.json <<EOF
    {
      "agents": { "defaults": { "workspace": "{{ agm_workspace }}" } },
      "plugins": { "load": { "paths": ["{{ justfile_directory() }}/openclaw/plugin"] } },
      "channels": { "telegram": { "allowFrom": ["$AGM_OWNER_TELEGRAM_ID"] } },
      "commands": { "ownerAllowFrom": ["telegram:$AGM_OWNER_TELEGRAM_ID"] },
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
    # Telegram polls one bot token exclusively, so a second checkout running a
    # gateway takes the owner's messages from the first. Local runs reach the
    # agent through `just message`, which needs no channel, so this leaves the
    # bot to whoever asked for it.
    if [ -n "${AGM_LOCAL_TELEGRAM:-}" ]; then
        telegram_enabled=true
    else
        telegram_enabled=false
    fi
    codex_auth="${CODEX_HOME:-$HOME/.codex}/auth.json"
    if [ ! -f "$codex_auth" ]; then
        echo "no model credential at $codex_auth; run: codex login" >&2
        exit 1
    fi
    cat >"{{ agm_config }}" <<EOF
    {
      "\$include": "./openclaw.json",
      "logging": { "file": "{{ agm_gateway_log }}" },
      "channels": { "telegram": { "enabled": $telegram_enabled } },
      "secrets": { "providers": { "codex": {
        "source": "file", "path": "$codex_auth", "mode": "json"
      } } }
    }
    EOF
    export OPENCLAW_CONFIG_PATH="{{ agm_config }}"
    export OPENCLAW_STATE_DIR="{{ agm_run }}/openclaw"
    export PATH="{{ justfile_directory() }}/.venv/bin:$PATH"
    # The release no longer reads the Codex CLI's login by itself, so the
    # checkout's store gets a profile that points at the access token in that
    # file rather than a copy of it. Pointing rather than importing leaves the
    # refresh token to the Codex CLI alone. `secrets apply` is a configuration
    # write, which the immutable mode refuses, so it runs before that is set.
    if ! npx openclaw models auth --agent main list | grep -q 'openai:codex-cli'; then
        cat >"{{ agm_run }}/codex-auth-plan.json" <<EOF
    {"version": 1, "protocolVersion": 1, "targets": [{
      "type": "auth-profiles.token.token",
      "path": "profiles.openai:codex-cli.token",
      "pathSegments": ["profiles", "openai:codex-cli", "token"],
      "agentId": "main",
      "authProfileProvider": "openai",
      "ref": { "source": "file", "provider": "codex", "id": "/tokens/access_token" }
    }]}
    EOF
        npx openclaw secrets apply --from "{{ agm_run }}/codex-auth-plan.json"
    fi
    export OPENCLAW_NIX_MODE=1
    # The release exits 0 when the gateway fails to start, so a run that never
    # reaches `ready` has to be turned into a failure here.
    npx openclaw gateway run --port "$port" 2>&1 |
        awk '{ print; fflush() } /\[gateway\] ready/ { ready = 1 } END { exit ready ? 0 : 1 }'

# Send one message to the agent this checkout is running, and print its reply.
message text:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -f "{{ agm_gateway_port }}" ] || [ ! -f "{{ agm_gateway_token }}" ]; then
        echo "this checkout has never run a gateway; start one with: just agent" >&2
        exit 1
    fi
    port="$(cat "{{ agm_gateway_port }}")"
    # `openclaw agent` answers from an embedded agent when the Gateway is
    # unreachable, which would report on code the gateway under test is not
    # running. Refusing here is what keeps a reply evidence of this checkout.
    if ! python3 -c 'import socket, sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), 2).close()' "$port" 2>/dev/null; then
        echo "nothing is listening on 127.0.0.1:$port; start the gateway with: just agent" >&2
        exit 1
    fi
    export OPENCLAW_GATEWAY_TOKEN="$(cat "{{ agm_gateway_token }}")"
    export OPENCLAW_GATEWAY_URL="ws://127.0.0.1:$port"
    export OPENCLAW_CONFIG_PATH="{{ agm_config }}"
    export OPENCLAW_STATE_DIR="{{ agm_run }}/openclaw"
    export PATH="{{ justfile_directory() }}/.venv/bin:$PATH"
    npx openclaw agent --agent main --session-key agent:main:local --message "{{ text }}"
