"""Dropping the runtime declaration reads as tidying: the route still runs, on
whichever runtime the release infers from the provider's base URL, and the agent
answers normally from a harness that owns its own thread and compaction.
"""

import json
from pathlib import Path

CONFIG = (
    Path(__file__).resolve().parent.parent / "openclaw" / "config" / "openclaw.json"
)

EMBEDDED_RUNTIME = "openclaw"


def test_the_model_provider_declares_the_embedded_runtime() -> None:
    provider = json.loads(CONFIG.read_text())["models"]["providers"]["openai"]

    assert provider["agentRuntime"]["id"] == EMBEDDED_RUNTIME
