"""The strategy stops reaching the agent when the plugin stops assembling it.

The plugin assembles what a turn carries, so nothing in the repository holds it:
a contribution dropped from that assembly leaves the file on disk whole and
every prompt without it.
"""

import subprocess
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
PLUGIN = REPOSITORY / "openclaw" / "plugin"
RENDERING = REPOSITORY / "knowledge" / "strategy.md"


def _system_context() -> str:
    # Imported rather than run: the module's own entry point prints the length
    # of what it assembles, not the assembly.
    contributed = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            (
                f"const {{ systemContext }} = await import({str(PLUGIN / 'index.mjs')!r});\n"
                "process.stdout.write(systemContext());\n"
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return contributed.stdout


def _mechanics_core() -> str:
    built = subprocess.run(
        ["node", str(PLUGIN / "mechanics.mjs")],
        check=True,
        capture_output=True,
        text=True,
    )
    return built.stdout.strip()


def test_the_plugin_contributes_both_halves_to_every_turn() -> None:
    """The deploy's probe holds the assembled prompt against what this same
    entry reports, so a concatenation that dropped a half would shorten both
    sides of that comparison and pass it.
    """
    contributed = _system_context()

    assert contributed.startswith(_mechanics_core())
    assert contributed.endswith(RENDERING.read_text(encoding="utf-8").strip())
