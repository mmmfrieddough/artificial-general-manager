# Every recipe here develops the agent. The ones that run it run the development
# installation, whose credentials are test credentials; an installation anyone
# uses is installed with `infra/`, never run from a checkout.

# `uv`, `node`, and `just` are installed by hand; `just install` brings the rest.
# Node has to clear the OpenClaw release's own floor, which `package-lock.json` names.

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
check: fmt-check lint types workflows doc-references doc-links catalog parity compaction secrets secret-rules test plugin verify-harness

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

# Lint the workflows that hold deploy credentials, and the Dependabot and
# pre-commit configuration beside them.
workflows:
    uv run pre-commit run --all-files actionlint
    uv run zizmor --offline .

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

# Fail when the agent's configuration compacts inside the turn rather than after delivery.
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

# The context plugin's tests.
plugin:
    node --test 'tests/*.test.mjs'

# The draft harness's fidelity suite against `docs/research/espn-draft-api.md`.
verify-harness:
    npm --prefix tools/espn-draft-harness run verify

agm_test_credentials := env('XDG_CONFIG_HOME', home_directory() / '.config') / 'agm' / 'test.env'

# Everything the development installation keeps, per checkout, laid out the way
# `infra/local/agm.py` lays out any installation's prefix.
agm_run := justfile_directory() / '.run'
agm_state := agm_run / 'state'

# The Telegram account messaging the test bot is the one the installation answers.
agm_load_test_credentials := '''
credentials="''' + agm_test_credentials + '''"
if [ ! -f "$credentials" ]; then
    echo "no test credentials at $credentials; CONTRIBUTING.md says what goes in it" >&2
    exit 1
fi
# Values another installation's shell may carry would otherwise steer this one.
unset AGM_ESPN_PROFILE AGM_ESPN_CREDENTIALS AGM_STATE_DB AGM_OBSERVATIONS_DB AGM_HISTORY_DB AGM_MODEL_RUNS_DB TELEGRAM_BOT_TOKEN
set -a
. "$credentials"
set +a
: "${AGM_TEST_TELEGRAM_USER_ID:?not set in $credentials}"
export AGM_OWNER_TELEGRAM_ID="$AGM_TEST_TELEGRAM_USER_ID"
export AGM_STATE_DIR="''' + agm_state + '''"
launch=(python3 infra/local/agm.py --prefix "''' + agm_run + '''" --source "''' + justfile_directory() + '''")
'''

# Preview this checkout's recorded data without starting the agent or using credentials.
dashboard:
    @env -i .venv/bin/fantasy-dashboard-preview

# Run the development installation from this checkout, on the configuration's `dev` model, the `configured` one, or any model named.
[positional-arguments]
agent model="dev":
    #!/usr/bin/env bash
    set -euo pipefail
    {{ agm_load_test_credentials }}
    : "${AGM_TEST_MANAGER_SWID:?not set in $credentials}"
    : "${AGM_TEST_MANAGER_ESPN_S2:?not set in $credentials}"
    # The test league this checkout holds is the only league this installation
    # is given. Both the pair and the binding are rewritten on every start, so
    # refreshed cookies, a new season, or another claimed league arrive with a
    # restart.
    league="$(python3 tools/test-league-pool/pool.py claim)"
    AGM_TEST_LEAGUE="$league" .venv/bin/python - <<'BIND'
    import asyncio
    import os
    import sys

    from espn_fantasy import staged_credentials
    from espn_fantasy.transport import EspnHttpClient
    from fantasy_state import (
        NotConfigured,
        bind_league,
        install_credentials,
        read_installation,
    )

    credentials = staged_credentials(
        swid=os.environ["AGM_TEST_MANAGER_SWID"],
        espn_s2=os.environ["AGM_TEST_MANAGER_ESPN_S2"],
    )
    install_credentials(credentials)


    async def bind() -> str | None:
        client = EspnHttpClient(credentials=lambda: credentials)
        try:
            checked = await bind_league(
                client,
                swid=credentials.swid,
                league_id=int(os.environ["AGM_TEST_LEAGUE"]),
            )
        finally:
            await client.aclose()
        return None if checked.identity else checked.detail


    try:
        failure = asyncio.run(bind())
    except Exception as error:
        failure = str(error)
    if failure:
        # A binding to the league this checkout holds is good enough to start
        # on, which keeps a start working while ESPN is unreachable; the
        # failure is still printed.
        try:
            kept = read_installation().league_id == int(os.environ["AGM_TEST_LEAGUE"])
        except NotConfigured:
            kept = False
        if not kept:
            raise SystemExit(f"could not bind the test league: {failure}")
        print(f"kept the existing test league binding: {failure}", file=sys.stderr)
    BIND
    : "${AGM_TEST_TELEGRAM_BOT_TOKEN:?not set in $credentials}"
    mkdir -p "{{ agm_run }}"
    (umask 077; printf '%s\n' \
        "TELEGRAM_BOT_TOKEN=$AGM_TEST_TELEGRAM_BOT_TOKEN" \
        "AGM_OWNER_TELEGRAM_ID=$AGM_TEST_TELEGRAM_USER_ID" \
        "AGM_ESPN_WRITE_MODE=enabled" >"{{ agm_run }}/secrets.env")
    # Every checkout on a machine shares the one test bot, and Telegram allows one
    # poller per bot, so a checkout takes the channel only when asked.
    # `just message` reaches the agent without it.
    if [ -z "${AGM_LOCAL_TELEGRAM:-}" ]; then
        launch+=(--without-telegram)
    fi
    if [ "$1" != configured ]; then
        launch+=(--model "$1")
    fi
    exec "${launch[@]}"

# Run an `openclaw` command against this checkout's development installation, not `~/.openclaw`.
[positional-arguments]
openclaw *args:
    #!/usr/bin/env bash
    set -euo pipefail
    {{ agm_load_test_credentials }}
    exec "${launch[@]}" openclaw "$@"

# List the test leagues and who holds each, or `claim [number]`, `release`, or `create [teams]`.
[positional-arguments]
league *args:
    #!/usr/bin/env bash
    set -euo pipefail
    # Only creating a league needs the accounts' cookies.
    if [ -f "{{ agm_test_credentials }}" ]; then
        set -a
        . "{{ agm_test_credentials }}"
        set +a
    fi
    exec python3 tools/test-league-pool/pool.py "$@"

# Send one message to the agent this checkout is running, and print its reply.
message text: (_gateway "message" text)

# Print the current fantasy reference the development installation would give the agent's next turn.
reference:
    #!/usr/bin/env bash
    set -euo pipefail
    {{ agm_load_test_credentials }}
    exec "{{ justfile_directory() }}/.venv/bin/fantasy-reference"

# The service keys a repeat on the stretch of the history it covers, so the same
# polls again within minutes answer with the earlier turn rather than starting
# another.
# Deliver what the recorder kept over its latest polls of this checkout's test league to the agent this checkout is running, as the events service would.
event count="1": (_gateway "event" count)

[private]
_gateway kind subject:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -f "{{ agm_state }}/gateway-port" ] || [ ! -f "{{ agm_state }}/gateway-token" ]; then
        echo "this checkout has never run a gateway; start one with: just agent" >&2
        exit 1
    fi
    port="$(cat "{{ agm_state }}/gateway-port")"
    if ! python3 -c 'import socket, sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), 2).close()' "$port" 2>/dev/null; then
        echo "nothing is listening on 127.0.0.1:$port; start the gateway with: just agent" >&2
        exit 1
    fi
    {{ agm_load_test_credentials }}
    export OPENCLAW_GATEWAY_TOKEN="$(cat "{{ agm_state }}/gateway-token")"
    export OPENCLAW_GATEWAY_URL="ws://127.0.0.1:$port/"
    python="{{ justfile_directory() }}/.venv/bin/python"
    if [ "{{ kind }}" = message ]; then
    "$python" - "{{ subject }}" <<'ASK'
    import asyncio
    import json
    import os
    import sys
    import uuid

    from websockets.asyncio.client import connect


    async def request(socket, method, params, seconds=30, retry=False):
        """The answer's payload, or None for an error the Gateway marks retryable
        when `retry` is set."""
        request_id = str(uuid.uuid4())
        await socket.send(json.dumps({"type": "req", "id": request_id, "method": method, "params": params}))
        async with asyncio.timeout(seconds):
            while True:
                frame = json.loads(await socket.recv())
                if isinstance(frame, dict) and frame.get("type") == "res" and frame.get("id") == request_id:
                    if not frame.get("ok"):
                        error = frame.get("error")
                        if retry and isinstance(error, dict) and error.get("retryable"):
                            return None
                        sys.exit(f"{method}: {error}")
                    return frame.get("payload")


    async def after(socket, key, retry=False):
        """What the transcript holds after the message sent under `key`, each with its run."""
        history = await request(socket, "chat.history", {"sessionKey": "main", "limit": 200}, retry=retry)
        if history is None:
            return []
        messages = history["messages"]
        asked = [i for i, message in enumerate(messages) if message.get("idempotencyKey") == f"{key}:user"]
        return [(message, (message.get("__openclaw") or {}).get("runId")) for message in messages[asked[-1] + 1:]] if asked else []


    async def main():
        async with connect(os.environ["OPENCLAW_GATEWAY_URL"], max_size=None) as socket:
            await request(socket, "connect", {
                "minProtocol": 1,
                "maxProtocol": 4,
                "client": {"id": "gateway-client", "version": "0.1.0", "platform": "python", "mode": "backend"},
                "role": "operator",
                # Only an admin connection may set the originating route below.
                "scopes": ["operator.admin"],
                "auth": {"token": os.environ["OPENCLAW_GATEWAY_TOKEN"]},
            })
            key = f"message:{uuid.uuid4()}"
            await request(socket, "chat.send", {
                "sessionKey": "main",
                "message": sys.argv[1],
                # Routes the turn as the owner's Telegram conversation; without
                # `deliver` the reply is not sent to Telegram.
                "originatingChannel": "telegram",
                "originatingTo": os.environ["AGM_OWNER_TELEGRAM_ID"],
                "idempotencyKey": key,
            })
            # A session command starts no turn. The Gateway acts on it after
            # admitting it, and a message that arrives in between is refused or
            # dropped with the conversation it joined, so this waits for the
            # acknowledgement the Gateway writes once the conversation is new.
            # Its history reads fail as retryable while it swaps the session, and
            # a turn already running can hold the command as long as a reply.
            if sys.argv[1].split()[:1] in (["/new"], ["/reset"]):
                try:
                    async with asyncio.timeout(630):
                        while not await after(socket, key, retry=True):
                            await asyncio.sleep(0.2)
                except TimeoutError:
                    sys.exit("the Gateway did not confirm the new conversation")
                print("(a fresh conversation)")
                return
            # A message sent while a turn runs is answered by that turn or a later
            # one, not under the run id chat.send returns, so the reply is followed
            # from the message itself, which the transcript keys by ours.
            async with asyncio.timeout(630):
                answering = None
                while answering is None:
                    await asyncio.sleep(2)
                    answering = next((run for _, run in await after(socket, key) if run), None)
                await request(socket, "agent.wait", {"runId": answering, "timeoutMs": 600_000}, seconds=630)
                reply = await after(socket, key)
        # A later message folded into the same turn is answered after this one,
        # unless the turn reached both before replying to either.
        replies = []
        for message, run in reply:
            if message.get("role") == "user" and replies:
                break
            if run == answering and message.get("role") == "assistant":
                replies.extend(block["text"] for block in message.get("content") or [] if isinstance(block, dict) and block.get("type") == "text")
        print(replies[-1] if replies else "(no reply)")


    asyncio.run(main())
    ASK
    else
    # Returns once the Gateway admits the event; the turn's reply, if it has one,
    # goes to the owner's Telegram chat rather than here.
    "$python" - "{{ subject }}" <<'DELIVER'
    import asyncio
    import sys
    from datetime import UTC, datetime

    from fantasy_events.events import wake_for
    from fantasy_events.gateway import configured_delivery
    from fantasy_state import LEAGUE, open_history, read_installation


    async def main(count: int) -> None:
        if count < 1:
            sys.exit("give a count of one or more")
        installation = read_installation()
        history = open_history(readonly=True)
        try:
            latest = history.latest_attempt()
            until = 0 if latest is None else latest.attempt_id
            polls = [
                poll
                for poll in history.attempts(source=LEAGUE, after=0, until=until)
                if (poll.scope or {}).get("league_id") == installation.league_id
            ]
            if not polls:
                sys.exit("the recorder has not read the test league yet")
            # Never from before the league's first read, which keeps everything
            # already there.
            start = polls[max(len(polls) - count - 1, 0)].attempt_id
            wake = wake_for(
                history, installation, after=start, until=until, seen_at=datetime.now(UTC)
            )
        finally:
            history.close()
        if wake is None:
            sys.exit("those polls kept nothing the service announces")
        await configured_delivery()(wake)
        print(wake.message)


    asyncio.run(main(int(sys.argv[1])))
    DELIVER
    fi
