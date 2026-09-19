"""The way the declared wake stops working without saying so.

The wake prompt is sent verbatim as the scheduled user message, and it is the
only thing that carries the wake's procedure: it names a skill, and the skill
is what any turn can read. A prompt naming a skill the model is not offered
leaves the wake with nothing to work through, and a wake that reads no skill
ends as quietly as a healthy one.
"""

import json
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parent.parent
CONFIGURATION = REPOSITORY / "openclaw" / "config" / "openclaw.json"


def _defaults() -> dict[str, Any]:
    configured = json.loads(CONFIGURATION.read_text(encoding="utf-8"))
    defaults: dict[str, Any] = configured["agents"]["defaults"]
    return defaults


def test_the_wake_prompt_names_one_skill_the_model_is_offered() -> None:
    defaults = _defaults()
    offered = set(defaults["skills"])
    named = {name for name in offered if name in defaults["heartbeat"]["prompt"]}

    assert named, (
        "the wake prompt names no skill the model is offered, so the wake "
        "carries no procedure and ends as quietly as a healthy one"
    )
