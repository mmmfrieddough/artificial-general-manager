#!/usr/bin/env python3
"""Install the agent on this machine, to a prefix of its own.

Does without privilege what the host role does with it: copies the source,
builds its environment from the lockfile, installs the pinned release, and
writes a launcher, which assembles the workspace and the configuration each time
it starts. Once installed, the checkout this ran from plays no part in running
it. Running it again over an existing prefix replaces the source and keeps the
secrets, the state, and the memory files.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]

SECRETS_TEMPLATE = """\
# This installation's own values. README.md says where each comes from.
TELEGRAM_BOT_TOKEN=
AGM_OWNER_TELEGRAM_ID=
# disabled, dry-run, or enabled. Unset is disabled.
AGM_ESPN_WRITE_MODE=
"""


def default_prefix() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "agm"
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "agm"


def run(command: list[str], cwd: Path, **environment: str) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True, env={**os.environ, **environment})


def install(prefix: Path) -> Path:
    for tool in ("git", "uv", "npm", "node"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} is not on PATH; README.md lists the requirements")
    # The tracked files alone, so nothing a checkout accumulates is carried.
    listed = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPOSITORY,
        check=False,
        capture_output=True,
        text=True,
    )
    tracked = [name for name in listed.stdout.split("\0") if name]
    if listed.returncode or not tracked:
        raise SystemExit(
            f"git lists no files in {REPOSITORY}; install from a clone made with"
            " git clone"
        )
    source = prefix / "source"
    if source.exists():
        shutil.rmtree(source)
    for name in tracked:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPOSITORY / name, target)
    run(
        ["uv", "sync", "--frozen", "--no-dev"],
        source,
        UV_PROJECT_ENVIRONMENT=str(source / ".venv"),
    )
    run(["npm", "ci", "--no-fund", "--no-audit"], source)
    (prefix / "state").mkdir(exist_ok=True)
    secrets = prefix / "secrets.env"
    if not secrets.exists():
        secrets.write_text(SECRETS_TEMPLATE, encoding="utf-8")
        secrets.chmod(0o600)
    launcher = prefix / "bin" / "agm"
    launcher.parent.mkdir(exist_ok=True)
    shutil.copyfile(source / "infra" / "local" / "agm.py", launcher)
    launcher.chmod(0o755)
    return launcher


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prefix", type=Path, default=default_prefix())
    prefix = parser.parse_args().prefix.expanduser().resolve()
    launcher = install(prefix)
    print(f"\nInstalled to {prefix}")
    print(f"Next, fill in {prefix / 'secrets.env'}, then start it with:")
    print(f'  "{launcher}"')


if __name__ == "__main__":
    main()
