"""Ways the declared wake stops working without saying so.

OpenClaw's heartbeat preflight skips the poll with `empty-heartbeat-file` when
every line of HEARTBEAT.md is blank, a heading, a fence, or a bare list stub,
and raises no alert for the skip. The file is prose, so trimming it back to a
heading and an empty list stops the declared wake silently. The wake's own
procedure is a skill, named by the prompt and by the file because neither
reaches every wake, and a wake that reads no skill ends as quietly as a
healthy one. The file stays off an ordinary turn by one setting, whose loss
is silent in the other direction.
"""

import json
import re
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parent.parent
HEARTBEAT = REPOSITORY / "openclaw" / "workspace" / "HEARTBEAT.md"
CONFIGURATION = REPOSITORY / "openclaw" / "config" / "openclaw.json"

# The preflight strips HTML comments before deciding, so a file that is
# entirely one counts as empty.
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# The safe subset of what the preflight counts: a line opening with a letter,
# digit, quote, or paren is content under every clause of that rule.
PROSE = re.compile(r"^[A-Za-z0-9(\"']")


def _defaults() -> dict[str, Any]:
    configured = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    defaults: dict[str, Any] = configured["agents"]["defaults"]
    return defaults


def test_the_wake_checklist_carries_a_line_the_release_counts() -> None:
    lines = COMMENT.sub("", HEARTBEAT.read_text(encoding="utf-8")).splitlines()

    assert [line for line in lines if PROSE.match(line.strip())], (
        f"{HEARTBEAT.name} carries nothing the release reads as an instruction, "
        "so the wake it directs would be skipped rather than run"
    )


def test_both_wake_surfaces_name_one_skill_the_model_is_offered() -> None:
    defaults = _defaults()
    offered = set(defaults["skills"])
    # Neither surface reaches every wake on its own: an event-woken run
    # resolves a different prompt body, and only the file is injected there.
    by_prompt = {name for name in offered if name in defaults["heartbeat"]["prompt"]}
    by_file = {
        name for name in offered if name in HEARTBEAT.read_text(encoding="utf-8")
    }

    assert by_prompt & by_file, (
        "the wake prompt and the wake file do not name one skill the model is "
        "offered, so some wake carries no procedure and ends as quietly as a "
        "healthy one"
    )


def test_the_wake_file_stays_off_an_ordinary_turn() -> None:
    """Restored to its default, the file returns to the system prompt of every
    conversational turn, which nothing else here notices.
    `openclaw/config/README.md` carries why this flag is what excludes it.
    """
    heartbeat = _defaults()["heartbeat"]

    assert heartbeat.get("includeSystemPromptSection") is False, (
        "agents.defaults.heartbeat.includeSystemPromptSection is not false, "
        "which is what keeps the wake off a turn that is not one"
    )
