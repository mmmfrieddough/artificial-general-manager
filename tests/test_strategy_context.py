"""The strategy, the season model's description and the mechanics reach every
turn only if the plugin assembles them."""

import subprocess
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
PLUGIN = REPOSITORY / "openclaw" / "plugin"
RENDERING = REPOSITORY / "knowledge" / "strategy.md"
MODEL = REPOSITORY / "knowledge" / "season-model.md"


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


def test_the_plugin_contributes_every_part_to_every_turn() -> None:
    """The deploy's probe holds the assembled prompt against what this same
    entry reports, so a concatenation that dropped a part would shorten both
    sides of that comparison and pass it.
    """
    contributed = _system_context()

    assert contributed == "\n\n".join(
        (
            _mechanics_core(),
            MODEL.read_text(encoding="utf-8").strip(),
            RENDERING.read_text(encoding="utf-8").strip(),
        )
    )
