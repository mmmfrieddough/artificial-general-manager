"""A skill that never reaches the model leaves no trace: the model is told of
nothing and every turn still answers normally.
"""

import json
import re
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
SKILLS = REPOSITORY / "openclaw" / "workspace" / "skills"
CONFIGURATION = REPOSITORY / "openclaw" / "config" / "openclaw.json"
PLUGIN_MANIFEST = REPOSITORY / "openclaw" / "plugin" / "openclaw.plugin.json"

COMMAND_NAME = re.compile(r"^[a-z0-9_]{1,32}$")
"""What Telegram accepts. A hyphen fails registration for the whole menu."""

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def _packaged() -> dict[str, Path]:
    return {skill.parent.name: skill for skill in SKILLS.rglob("SKILL.md")}


def _frontmatter(skill: Path) -> dict[str, str]:
    block = FRONTMATTER.match(skill.read_text(encoding="utf-8"))
    assert block is not None, f"{skill} carries no frontmatter"
    return {
        key.strip(): value.strip()
        for key, _, value in (line.partition(":") for line in block[1].splitlines())
    }


def test_every_allowlisted_skill_is_packaged() -> None:
    configured = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    packaged = set(_packaged())

    # Containment rather than equality: the allowlist is a capability control,
    # so packaging a skill must not be what exposes it.
    assert packaged >= set(configured["agents"]["defaults"]["skills"])


def test_every_skill_declares_what_the_command_menu_needs() -> None:
    for skill in SKILLS.rglob("SKILL.md"):
        declared = _frontmatter(skill)

        # The directory name is only a fallback, so a disagreement between the
        # two registers one name and allowlists the other.
        assert declared["name"] == skill.parent.name
        assert COMMAND_NAME.match(declared["name"])
        assert declared["description"]
        # Defaulting a skill that should not be a command exposes it as one.
        assert declared["user-invocable"] in {"true", "false"}


def test_the_menu_offers_exactly_what_the_owner_can_run() -> None:
    configured = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    manifest = json.loads(PLUGIN_MANIFEST.read_text(encoding="utf-8"))
    packaged = _packaged()
    menu = {
        entry["command"]
        for entry in configured["channels"]["telegram"]["customCommands"]
    }

    # A menu entry sends its name as ordinary text, so this flag is what
    # dispatches it into the skill. Off, the model answers plausibly instead.
    assert configured["commands"].get("text", True) is True

    # This is the whole menu only while native registration stays off. A skill
    # or plugin command left out is one the owner is never offered, and an
    # entry naming anything else reaches the model as bare text with nothing
    # behind it.
    assert menu == {
        name
        for name in configured["agents"]["defaults"]["skills"]
        if _frontmatter(packaged[name])["user-invocable"] == "true"
    } | {
        alias["name"]
        for alias in manifest.get("commandAliases", [])
        if alias.get("kind") == "runtime-slash"
    }
