"""Putting a file in place under readers that never stop reading it."""

import json
import os
from pathlib import Path
from tempfile import mkstemp
from typing import Any


def replace_json(path: Path, payload: Any) -> None:
    """Put a document in place as JSON, as `replace_text` does."""
    replace_text(path, json.dumps(payload))


def replace_text(path: Path, text: str) -> None:
    """Put a document in place, or leave the one already there untouched.

    A concurrent reader sees one document or the other, never a partial one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # `mkstemp` opens at 0600 whatever the umask, and the rename carries that
    # onto the file, so a mode loosened by hand is repaired rather than kept.
    descriptor, staged = mkstemp(dir=path.parent, prefix=path.name, suffix=".staged")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            # A rename can reach the disk ahead of the bytes it renames, which
            # would leave an empty document where a working one was.
            os.fsync(file.fileno())
        os.replace(staged, path)
    except BaseException:
        # Not `Exception`: a cancellation would otherwise leave the document staged.
        os.unlink(staged)
        raise
