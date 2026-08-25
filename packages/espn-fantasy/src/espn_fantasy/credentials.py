"""ESPN credential material, the seam that supplies it, and the file it lives in.

Read per request: the pair can change while a client is alive.
"""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkstemp


@dataclass(frozen=True, slots=True, repr=False)
class EspnCredentials:
    """The only two cookies ESPN Fantasy requires, and the only two ever sent."""

    swid: str
    espn_s2: str

    def __repr__(self) -> str:
        return "EspnCredentials(<redacted>)"


type CredentialProvider = Callable[[], EspnCredentials]


def load_credentials(path: Path) -> EspnCredentials:
    """Raises `OSError` where the file is absent, and `ValueError`, `KeyError`,
    or `TypeError` where its contents are not a pair."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    return EspnCredentials(swid=payload["swid"], espn_s2=payload["espn_s2"])


def install_credentials(path: Path, credentials: EspnCredentials) -> None:
    """Put a pair in place, or leave the installed one untouched.

    A concurrent reader sees one pair or the other, never a partial one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # `mkstemp` opens at 0600 whatever the umask, and the rename carries that
    # onto the bundle, so a mode loosened by hand is repaired rather than kept.
    descriptor, staged = mkstemp(dir=path.parent, prefix=path.name, suffix=".staged")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump({"swid": credentials.swid, "espn_s2": credentials.espn_s2}, file)
            file.flush()
            # A rename can reach the disk ahead of the bytes it renames, which
            # would leave an empty bundle where a working one was.
            os.fsync(file.fileno())
        os.replace(staged, path)
    except BaseException:
        # Not `Exception`: a cancellation would otherwise leave the pair staged.
        os.unlink(staged)
        raise
