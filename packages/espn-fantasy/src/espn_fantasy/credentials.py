"""ESPN credential material and the seam that supplies it.

Read per request: the pair can change while a client is alive.
"""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, repr=False)
class EspnCredentials:
    """The only two cookies ESPN Fantasy requires, and the only two ever sent."""

    swid: str
    espn_s2: str

    def __repr__(self) -> str:
        return "EspnCredentials(<redacted>)"


type CredentialProvider = Callable[[], EspnCredentials]
