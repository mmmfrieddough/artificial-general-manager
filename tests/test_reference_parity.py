"""A parity check that has stopped comparing reports a clean tree exactly as a
genuinely clean one does.
"""

import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
CHECK = REPOSITORY / "tools" / "check-reference-parity" / "check.py"


def _run(*packages: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), *(str(package) for package in packages)],
        check=False,
        capture_output=True,
        text=True,
    )


def _package(root: Path, name: str, body: str) -> Path:
    package = root / name
    package.mkdir()
    (package / "module.py").write_text(body, encoding="utf-8")
    return package


def test_every_read_the_reference_assembles_has_a_tool_behind_it() -> None:
    result = _run()
    assert result.returncode == 0, result.stdout


def test_a_read_no_adapter_makes_is_reported(tmp_path: Path) -> None:
    # `read_players` is imported and never called on both sides, which is
    # what separates a read a module makes from a name it has in scope.
    reference = _package(
        tmp_path,
        "reference",
        "from espn_fantasy import read_pending_transactions, read_players, read_roster\n"
        "\n"
        "def assemble(http):\n"
        "    return read_roster(http), read_pending_transactions(http)\n",
    )
    adapter = _package(
        tmp_path,
        "adapter",
        "from espn_fantasy import read_players, read_roster\n"
        "\n"
        "def tool(http):\n"
        "    return read_roster(http)\n",
    )

    result = _run(reference, adapter)

    assert result.returncode == 1, result.stdout
    assert "read_pending_transactions" in result.stdout
    assert "read_players" not in result.stdout
    assert "read_roster" not in result.stdout
