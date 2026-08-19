"""A checker whose patterns stop matching reports a clean tree, so a broken
pattern looks exactly like a repository whose references all resolve.
"""

import subprocess
import sys
from pathlib import Path

CHECK = (
    Path(__file__).resolve().parent.parent / "tools" / "check-doc-links" / "check.py"
)

# Interpolated rather than spelled out: a literal path under this directory
# would itself be a finding for the planning-reference check.
DOCS = "docs"


def test_both_reference_forms_are_caught(tmp_path: Path) -> None:
    (tmp_path / DOCS).mkdir()
    (tmp_path / DOCS / "present.md").write_text("Here.\n")
    (tmp_path / "top.md").write_text("Here.\n")
    # Nested, so that a link resolved against the repository root rather than
    # against this file's own directory fails.
    (tmp_path / DOCS / "guide.md").write_text(
        "A live sibling link to [what is there](present.md#section),\n"
        "a live one up and back to [the top](../top.md),\n"
        f"a live root-relative one to [the same file](/{DOCS}/present.md),\n"
        "a dead sibling link to [what is not](absent.md),\n"
        'a dead titled one to [nor this](gone.md "Title"),\n'
        f"a live path at `{DOCS}/present.md`, a dead one at `{DOCS}/absent.md`,\n"
        f"an upstream path quoted as `lib/openclaw/{DOCS}/channels/telegram.md`,\n"
        f"the method name `tools/call`, and <https://example.invalid/{DOCS}/x.md>.\n"
    )

    result = subprocess.run(
        [sys.executable, str(CHECK), str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1, result.stdout
    assert f"{DOCS}/guide.md:4: absent.md" in result.stdout
    assert f"{DOCS}/guide.md:5: gone.md" in result.stdout
    assert f"{DOCS}/guide.md:6: {DOCS}/absent.md" in result.stdout
    # Exactly three: the quoted upstream path, the method name, and the bare URL
    # are all left alone.
    assert "3 dangling reference(s) found." in result.stdout
