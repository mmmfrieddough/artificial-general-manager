"""Ways the mechanics stop reaching the agent without saying so.

The handbook arrives in two halves. The core is assembled when a turn is built,
so nothing in the repository holds what a prompt actually carries. The modules
behind it are files the agent opens by name, and it has no way to list a
directory, so the names in the operating contract are the only route to them:
a name that drifts leaves the agent guessing filenames, failing, and answering
from the summary anyway.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import yaml

REPOSITORY = Path(__file__).resolve().parent.parent
PLUGIN = REPOSITORY / "openclaw" / "plugin"
SOURCE = REPOSITORY / "knowledge" / "espn-mechanics"
INSTALLED = REPOSITORY / "openclaw" / "workspace" / "mechanics"
CONTRACT = REPOSITORY / "openclaw" / "workspace" / "AGENTS.md"

CLAIM_ID = re.compile(r"[A-Z]+-C\d+")
MARKED = re.compile(r"\[[A-Z]+-C\d+ · (\w+)\]")
TITLE = re.compile(r"^# (.+)$", re.MULTILINE)


def _core() -> str:
    built = subprocess.run(
        ["node", str(PLUGIN / "mechanics.mjs")],
        check=True,
        capture_output=True,
        text=True,
    )
    return built.stdout


def _modules() -> list[tuple[str, Path]]:
    """Parsed properly, unlike the build, which ships without dependencies and
    reads the same file by hand.
    """
    manifest = yaml.safe_load((SOURCE / "manifest.yaml").read_text(encoding="utf-8"))
    return [(module["id"], SOURCE / module["file"]) for module in manifest["modules"]]


def test_the_manifest_lists_every_module_on_disk() -> None:
    on_disk = {module for module in SOURCE.glob("*.md") if module.name != "README.md"}

    assert {module for _, module in _modules()} == on_disk, (
        "manifest.yaml and the module directory disagree, so a module is either "
        "absent from the handbook or named and missing"
    )


def test_the_installed_modules_are_what_the_build_produces(tmp_path: Path) -> None:
    """They are generated and committed, so the workspace tree stays literally
    what the deployment installs. `just mechanics` is what repairs this.
    """
    subprocess.run(
        ["node", str(PLUGIN / "mechanics.mjs"), str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    fresh = {p.name: p.read_text(encoding="utf-8") for p in tmp_path.glob("*.md")}
    installed = {p.name: p.read_text(encoding="utf-8") for p in INSTALLED.glob("*.md")}

    assert installed == fresh, (
        "openclaw/workspace/mechanics is stale against knowledge/espn-mechanics; "
        "run `just mechanics`"
    )


def test_the_contract_names_every_installed_module_and_only_those() -> None:
    """The agent cannot list a directory, so an unnamed module is unreachable
    and a named one that is absent is nine failed reads and a confident answer.
    """
    named = set(re.findall(r"`([a-z-]+\.md)`", CONTRACT.read_text(encoding="utf-8")))
    installed = {module.name for module in INSTALLED.glob("*.md")}

    assert named == installed, (
        f"the operating contract and {INSTALLED.name}/ disagree: "
        f"named and absent {sorted(named - installed)}, "
        f"installed and unnamed {sorted(installed - named)}"
    )


def test_the_core_carries_every_module_in_the_manifest_order() -> None:
    expected = [
        f"{TITLE.search(module.read_text(encoding='utf-8'))[1]} ({module_id})"  # type: ignore[index]
        for module_id, module in _modules()
    ]

    assert TITLE.findall(_core()) == expected, (
        "the core does not carry every module in the order manifest.yaml names "
        "them, so the agent silently lacks a subject and never asks for it"
    )


def test_the_core_carries_only_core_sections() -> None:
    below = [
        heading
        for heading in re.findall(r"^## (.+)$", _core(), re.MULTILINE)
        if heading != "Core mechanics"
    ]

    assert not below, f"detail reached every prompt: {sorted(set(below))}"


def test_no_claim_id_reaches_the_agent() -> None:
    surviving = sorted(
        set(CLAIM_ID.findall(_core()))
        | {
            found
            for module in INSTALLED.glob("*.md")
            for found in CLAIM_ID.findall(module.read_text(encoding="utf-8"))
        }
    )

    assert not surviving, (
        f"{len(surviving)} claim id(s) reached the agent, starting at "
        f"{surviving[0]}. The evidence tables that define them are stripped, and "
        "the agent has no path to this repository's documents, so an id costs "
        "tokens and resolves to nothing"
    )


def _shipped(module: Path) -> str:
    """The half of a module that reaches the agent, cut a second time here so
    the expectation below is not the build's own reading of the same file.
    """
    body = module.read_text(encoding="utf-8").split("\n---\n", 1)[1]
    start = body.find("\n## Evidence and unknowns\n")
    if start < 0:
        return body
    end = body.find("\n## ", start + 1)
    return body[:start] if end < 0 else body[:start] + body[end:]


def test_every_marked_claim_keeps_its_state_word() -> None:
    expected = sorted(
        state for _, module in _modules() for state in MARKED.findall(_shipped(module))
    )
    kept = sorted(
        state
        for module in INSTALLED.glob("*.md")
        for state in re.findall(r"\[(\w+)\]", module.read_text(encoding="utf-8"))
    )

    assert kept == expected, (
        "the strip dropped the state words with the ids beside them, so a "
        "disputed, observed, or inferred rule reaches the agent as a settled one"
    )


def test_no_module_ships_its_frontmatter_or_its_evidence_section() -> None:
    for module in INSTALLED.glob("*.md"):
        text = module.read_text(encoding="utf-8")
        assert "## Evidence and unknowns" not in text, module.name
        assert "last_verified:" not in text, module.name


def test_the_plugin_entry_loads() -> None:
    """Nothing else here imports it. A renamed export or a broken import would
    otherwise reach a host before it reached a failure.
    """
    entry = (
        f"const plugin = (await import({str(PLUGIN / 'index.mjs')!r})).default;\n"
        'if (typeof plugin?.register !== "function") throw new Error("no register");\n'
        "console.log(plugin.id);\n"
    )
    loaded = subprocess.run(
        ["node", "--input-type=module", "-e", entry],
        check=False,
        capture_output=True,
        text=True,
    )

    assert loaded.returncode == 0, loaded.stderr
    assert loaded.stdout.strip() == "agm-context"


def test_the_hook_reads_the_repository_from_a_copy_of_the_plugin(
    tmp_path: Path,
) -> None:
    """The Gateway runs a copy of the plugin's directory and nothing beside it,
    and the hook fails open, so a path worked out from the module's own
    location empties every Gateway turn while a checkout reads everything.
    """
    copy = tmp_path / "plugin"
    shutil.copytree(PLUGIN, copy)
    entry = (
        f"const plugin = (await import({str(copy / 'index.mjs')!r})).default;\n"
        "let hook;\n"
        f"plugin.register({{ rootDir: {str(PLUGIN)!r}, "
        "on: (name, run) => { if (name === 'before_prompt_build') hook ??= run; }, "
        "registerService: () => {}, registerTool: () => {} });\n"
        "process.stdout.write(String(hook().prependSystemContext.length));\n"
    )
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", entry],
        check=False,
        capture_output=True,
        text=True,
    )
    expected = subprocess.run(
        ["node", str(PLUGIN / "index.mjs")], check=True, capture_output=True, text=True
    )

    assert ran.returncode == 0, ran.stderr
    assert ran.stdout == expected.stdout.strip()


def test_the_manifest_declares_the_capability_the_gateway_starts_hooks_for() -> None:
    manifest = json.loads((PLUGIN / "openclaw.plugin.json").read_text(encoding="utf-8"))

    assert "hook" in manifest.get("activation", {}).get("onCapabilities", []), (
        "the plugin manifest does not declare the hook capability, so the "
        "Gateway never starts the hook while every local run still does: the "
        "deploy's probe would pass and no delivered turn would carry the core"
    )


def test_the_configuration_admits_the_plugin() -> None:
    configured = json.loads(
        (REPOSITORY / "openclaw" / "config" / "openclaw.json").read_text(
            encoding="utf-8"
        )
    )
    declared = json.loads((PLUGIN / "openclaw.plugin.json").read_text(encoding="utf-8"))

    assert declared["id"] in configured["plugins"]["allow"], (
        "plugins.allow is a positive allowlist, so a plugin missing from it "
        "does not load and the core reaches no turn"
    )
