"""Ways the strategy stops reaching the agent, or stops being the whole of it.

The plugin assembles what a turn carries, so nothing in the repository holds it:
a contribution dropped from that assembly leaves the file on disk whole, the
contract check reporting coverage, and every prompt without it. On the other
half, a contract check that has stopped matching reports an uncovered rendering
exactly as it reports a covered one.
"""

import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
CHECK = REPOSITORY / "tools" / "check-strategy-contract" / "check.py"
PLUGIN = REPOSITORY / "openclaw" / "plugin"
RENDERING = REPOSITORY / "knowledge" / "strategy.md"

# Interpolated rather than spelled out: a literal identifier would itself be a
# finding for the planning-reference check.
FAMILY = "STR"
ENTRY = f"### {FAMILY}-PRIN-01 \u2014 Hold the line\n"
SUBSECTION = "#### Where it bends\n"
WORKFLOW = f"### {FAMILY}-WF-DRAFT \u2014 Draft policy\n#### Required\n"


def _run(*arguments: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), *(str(argument) for argument in arguments)],
        check=False,
        capture_output=True,
        text=True,
    )


def _pair(root: Path, canonical: str, rendered: str) -> tuple[Path, Path]:
    specification = root / "specification.md"
    rendering = root / "rendering.md"
    specification.write_text(canonical, encoding="utf-8")
    rendering.write_text(rendered, encoding="utf-8")
    return specification, rendering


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


def test_the_shipped_strategy_covers_the_canonical_contract() -> None:
    result = _run()
    assert result.returncode == 0, result.stdout


def test_a_rule_left_out_of_the_rendering_is_reported(tmp_path: Path) -> None:
    result = _run(*_pair(tmp_path, ENTRY + SUBSECTION, "### Hold the line\n"))

    assert result.returncode == 1, result.stdout
    assert "Where it bends" in result.stdout


def test_a_subsection_the_rendering_promoted_to_an_entry_is_reported(
    tmp_path: Path,
) -> None:
    result = _run(
        *_pair(tmp_path, ENTRY + SUBSECTION, "### Hold the line\n### Where it bends\n")
    )

    assert result.returncode == 1, result.stdout
    assert "#### Where it bends" in result.stdout


def test_a_rendering_that_carries_more_than_the_specification_passes(
    tmp_path: Path,
) -> None:
    result = _run(*_pair(tmp_path, ENTRY, "### Hold the line\n### Decided later\n"))

    assert result.returncode == 0, result.stdout


def test_a_subsection_outside_the_mapped_families_is_not_demanded(
    tmp_path: Path,
) -> None:
    """A skill carries those, and demanding them here would push a workflow
    procedure into the strategy every prompt pays for.
    """
    result = _run(*_pair(tmp_path, ENTRY + WORKFLOW, "### Hold the line\n"))

    assert result.returncode == 0, result.stdout


def test_a_single_argument_is_refused_rather_than_paired_with_the_repository(
    tmp_path: Path,
) -> None:
    specification = tmp_path / "specification.md"
    specification.write_text(ENTRY, encoding="utf-8")

    assert _run(specification).returncode == 2


def test_the_plugin_contributes_both_halves_to_every_turn() -> None:
    """The deploy's probe holds the assembled prompt against what this same
    entry reports, so a concatenation that dropped a half would shorten both
    sides of that comparison and pass it.
    """
    contributed = _system_context()

    assert contributed.startswith(_mechanics_core())
    assert contributed.endswith(RENDERING.read_text(encoding="utf-8").strip())
