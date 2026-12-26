#!/usr/bin/env python3
"""Run an installation of the agent.

`agm` starts the Gateway, Fantasy Events, Fantasy Recorder, Fantasy Reference,
and Fantasy Model in the foreground and stops them all when any one ends.
`agm openclaw ...` runs an `openclaw` command against the installation rather
than against `~/.openclaw`.

Installed as `<prefix>/bin/agm`, it runs that prefix from the source copied into
`<prefix>/source`; `--prefix` and `--source`, given first, point it elsewhere.
Telegram is the only way anyone reaches an installation, so it refuses to start
without a bot token. `--without-telegram` is for the development installation,
which is reached through its Gateway instead. In a development checkout the
launcher also starts the local dashboard preview. `--model` runs the conversation
on another model than the configuration names, for that start only.
Everything that belongs to the installation comes from its prefix, never from
the environment it was started in, which may belong to another installation.
"""

import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path


def options(arguments: list[str]) -> tuple[Path, Path, bool, str | None, list[str]]:
    prefix = Path(__file__).resolve().parents[1]
    source = None
    telegram = True
    model = None
    while arguments[:1] in (
        ["--prefix"],
        ["--source"],
        ["--without-telegram"],
        ["--model"],
    ):
        flag, *arguments = arguments
        if flag == "--without-telegram":
            telegram = False
            continue
        value, *arguments = arguments
        if flag == "--prefix":
            prefix = Path(value).resolve()
        elif flag == "--model":
            model = value
        else:
            source = Path(value).resolve()
    return prefix, source or prefix / "source", telegram, model, arguments


PREFIX, SOURCE, TELEGRAM, MODEL, ARGUMENTS = options(sys.argv[1:])
CONFIG = PREFIX / "config"
STATE = PREFIX / "state"
WORKSPACE = PREFIX / "workspace"


def read_values() -> dict[str, str]:
    values = {}
    path = PREFIX / "secrets.env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            if separator and not name.lstrip().startswith("#"):
                value = value.strip()
                # Quotes around a value, as many `.env` files carry, are not
                # part of it: a quoted owner id would admit nobody.
                if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[name.strip()] = value
    required = ["AGM_OWNER_TELEGRAM_ID"] + (["TELEGRAM_BOT_TOKEN"] if TELEGRAM else [])
    missing = [name for name in required if not values.get(name)]
    if missing:
        raise SystemExit(f"no {' or '.join(missing)} in {path}")
    return values


def gateway_token() -> str:
    """Minted once and kept, so a restart leaves operator connections valid."""
    path = STATE / "gateway-token"
    if not path.exists():
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as token:
            token.write(secrets.token_hex(24))
    return path.read_text(encoding="utf-8").strip()


def gateway_port() -> int:
    """The recorded port while it is free, which keeps a restart on the same
    address, and otherwise a new one."""
    path = STATE / "gateway-port"
    candidates = [0]
    if path.exists():
        candidates.insert(0, int(path.read_text(encoding="utf-8")))
    for candidate in candidates:
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", candidate))
            except OSError:
                continue
            port = probe.getsockname()[1]
            path.write_text(str(port), encoding="utf-8")
            return port
    raise SystemExit("no free port for the Gateway")


def codex_auth() -> Path:
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return home / "auth.json"


def write_config(values: dict[str, str]) -> None:
    """The configuration the Gateway loads: the portable one as the source has
    it, and what belongs to this installation beside it, since includes are
    confined to the directory holding the configuration."""
    CONFIG.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        SOURCE / "openclaw" / "config" / "openclaw.json", CONFIG / "openclaw.json"
    )
    owner = values["AGM_OWNER_TELEGRAM_ID"]
    # Repeated per server: an MCP child inherits none of the Gateway's
    # environment beyond the SDK's fixed list.
    state = {"AGM_STATE_DIR": str(STATE)}
    installation = {
        "agents": {"defaults": {"workspace": str(WORKSPACE)}},
        "plugins": {"load": {"paths": [str(SOURCE / "openclaw" / "plugin")]}},
        "channels": {"telegram": {"allowFrom": [owner]}},
        "commands": {"ownerAllowFrom": [f"telegram:{owner}"]},
        "mcp": {
            "servers": {
                "espn-fantasy": {
                    "env": {
                        **state,
                        "AGM_ESPN_WRITE_MODE": values.get("AGM_ESPN_WRITE_MODE")
                        or "disabled",
                    }
                },
                "fantasy-tools": {"env": state},
                "fantasy-data": {"env": state},
            }
        },
    }
    (CONFIG / "installation.json").write_text(
        json.dumps(installation, indent=2), encoding="utf-8"
    )
    local = {
        "$include": "./openclaw.json",
        "logging": {"file": str(STATE / "openclaw.log")},
        "channels": {"telegram": {"enabled": TELEGRAM}},
        "secrets": {
            "providers": {
                "codex": {"source": "file", "path": str(codex_auth()), "mode": "json"}
            }
        },
    }
    if MODEL:
        local["agents"] = {"defaults": {"model": MODEL}}
    (CONFIG / "local.json").write_text(json.dumps(local, indent=2), encoding="utf-8")


def environment(values: dict[str, str], port: int) -> dict[str, str]:
    inherited = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("AGM_", "OPENCLAW_")) and name != "TELEGRAM_BOT_TOKEN"
    }
    return {
        **inherited,
        **values,
        "AGM_STATE_DIR": str(STATE),
        "OPENCLAW_CONFIG_PATH": str(CONFIG / "local.json"),
        "OPENCLAW_STATE_DIR": str(STATE / "openclaw"),
        "OPENCLAW_NIX_MODE": "1",
        "OPENCLAW_GATEWAY_TOKEN": gateway_token(),
        "OPENCLAW_GATEWAY_PORT": str(port),
        "OPENCLAW_GATEWAY_URL": f"ws://127.0.0.1:{port}/",
        "PATH": os.pathsep.join(
            [
                str(SOURCE / ".venv" / "bin"),
                str(SOURCE / "node_modules" / ".bin"),
                os.environ.get("PATH", ""),
            ]
        ),
    }


def adopt_codex_login(env: dict[str, str]) -> None:
    """Point the model profile at the Codex CLI's login rather than copy it, so
    ordinary `codex` use keeps it refreshed. `secrets apply` writes
    configuration, which `OPENCLAW_NIX_MODE` refuses, so it runs without it."""
    if not codex_auth().exists():
        raise SystemExit(f"no model credential at {codex_auth()}; run: codex login")
    listed = subprocess.run(
        ["openclaw", "models", "auth", "--agent", "main", "list"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if "openai:codex-cli" in listed.stdout:
        return
    plan = SOURCE / "infra" / "local" / "codex-auth-plan.json"
    unlocked = {
        name: value for name, value in env.items() if name != "OPENCLAW_NIX_MODE"
    }
    subprocess.run(
        ["openclaw", "secrets", "apply", "--from", str(plan)], env=unlocked, check=True
    )


def listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), 1).close()
    except OSError:
        return False
    return True


def serve(env: dict[str, str], port: int) -> int:
    gateway = subprocess.Popen(
        ["openclaw", "gateway", "run", "--port", str(port)], env=env
    )
    processes = [gateway]
    stopped = False

    def stop(*_: object) -> None:
        for process in processes:
            if process.poll() is None:
                process.terminate()

    def stop_on_signal(*_: object) -> None:
        nonlocal stopped
        stopped = True
        stop()

    signal.signal(signal.SIGINT, stop_on_signal)
    signal.signal(signal.SIGTERM, stop_on_signal)
    # Fantasy Events delivers on its first check, so it waits for the Gateway to
    # listen.
    while gateway.poll() is None and not listening(port):
        time.sleep(1)
    if gateway.poll() is not None:
        # The release exits 0 when the Gateway fails to start.
        print("the Gateway stopped before it listened", file=sys.stderr)
        return 1
    try:
        if not os.environ.get("AGM_GATEWAY_ONLY"):
            processes.append(subprocess.Popen(["fantasy-events"], env=env))
            processes.append(subprocess.Popen(["fantasy-recorder"], env=env))
            processes.append(subprocess.Popen(["fantasy-reference-service"], env=env))
            processes.append(subprocess.Popen(["fantasy-model-service"], env=env))
            if PREFIX == SOURCE / ".run":
                # The preview reads history under .run in its working
                # directory. It needs no installation secrets.
                preview = SOURCE / ".venv" / "bin" / "fantasy-dashboard-preview"
                processes.append(subprocess.Popen([preview], cwd=SOURCE, env={}))
        while all(process.poll() is None for process in processes):
            time.sleep(1)
    finally:
        stop()
        for process in processes:
            process.wait()
    return 0 if stopped else 1


def main() -> None:
    values = read_values()
    STATE.mkdir(parents=True, exist_ok=True)
    if ARGUMENTS[:1] == ["openclaw"]:
        # The running Gateway holds the recorded port, so it is read rather
        # than probed.
        recorded = STATE / "gateway-port"
        port = int(recorded.read_text()) if recorded.exists() else gateway_port()
        os.execvpe("openclaw", ARGUMENTS, environment(values, port))
    port = gateway_port()
    write_config(values)
    # One left by an earlier run may be of a league since unbound, and the
    # Gateway takes messages before the service has rendered another.
    (STATE / "reference.txt").unlink(missing_ok=True)
    # Reinstalls the shipped half of the workspace on every start, and seeds the
    # agent's own files only once.
    subprocess.run(
        [
            str(SOURCE / "infra" / "host" / "assemble-workspace.sh"),
            str(SOURCE / "openclaw" / "workspace"),
            str(SOURCE / "openclaw" / "memory-seed"),
            str(WORKSPACE),
        ],
        check=True,
    )
    env = environment(values, port)
    adopt_codex_login(env)
    sys.exit(serve(env, port))


if __name__ == "__main__":
    main()
