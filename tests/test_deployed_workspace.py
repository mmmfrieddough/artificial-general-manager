"""OpenClaw's heartbeat preflight skips the poll with `empty-heartbeat-file`
when every line of HEARTBEAT.md is blank, a heading, a fence, or a bare list
stub, and raises no alert for the skip. The file is prose, so trimming it back
to a heading and an empty list stops the declared wake silently.
"""

import re
from pathlib import Path

HEARTBEAT = (
    Path(__file__).resolve().parent.parent / "openclaw" / "workspace" / "HEARTBEAT.md"
)

# The preflight strips HTML comments before deciding, so a file that is
# entirely one counts as empty.
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# The safe subset of what the preflight counts: a line opening with a letter,
# digit, quote, or paren is content under every clause of that rule.
PROSE = re.compile(r"^[A-Za-z0-9(\"']")


def test_the_wake_checklist_carries_a_line_the_release_counts() -> None:
    lines = COMMENT.sub("", HEARTBEAT.read_text(encoding="utf-8")).splitlines()

    assert [line for line in lines if PROSE.match(line.strip())], (
        f"{HEARTBEAT.name} carries nothing the release reads as an instruction, "
        "so the wake it directs would be skipped rather than run"
    )
