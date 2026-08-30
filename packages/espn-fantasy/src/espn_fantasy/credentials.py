"""ESPN credential material, the seam that supplies it, and the file it lives in.

Read per request: the pair can change while a client is alive.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .files import replace_json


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


def staged_credentials(*, swid: str, espn_s2: str) -> EspnCredentials:
    """A submitted pair, held before anything is installed.

    Raises `ValueError` where a value could not be sent as a cookie. The
    message names the cookie and never the value.
    """
    return EspnCredentials(
        swid=_cookie_value("SWID", swid), espn_s2=_cookie_value("espn_s2", espn_s2)
    )


def _cookie_value(name: str, value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"the {name} value is empty")
    # Both go into one `Cookie` header, which a semicolon or an unprintable
    # character would break. A space would not, but no ESPN cookie holds one,
    # so it is a paste that took in more than the value.
    if ";" in value or " " in value or not value.isprintable():
        raise ValueError(f"the {name} value is not one a cookie header can hold")
    return value


def install_credentials(path: Path, credentials: EspnCredentials) -> None:
    """Put a pair in place, or leave the installed one untouched."""
    replace_json(path, {"swid": credentials.swid, "espn_s2": credentials.espn_s2})
