"""ESPN credential material and the seam that supplies it.

Credentials rotate through the owner's private chat while a client is alive
(ADR 0022), so the transport asks for them per request rather than capturing a
pair at construction. Staging, validation, and atomic replacement of the
protected bundle are separate responsibilities and are not implemented here.
"""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, repr=False)
class EspnCredentials:
    """The only two cookies ESPN Fantasy requires, and the only two ever sent.

    The generated `__repr__` is suppressed rather than merely avoided: an
    `espn_s2` reaching a log line, a traceback, or an assertion diff is the one
    failure here that a later commit cannot repair.
    """

    swid: str
    espn_s2: str

    def __repr__(self) -> str:
        return "EspnCredentials(<redacted>)"


type CredentialProvider = Callable[[], EspnCredentials]
