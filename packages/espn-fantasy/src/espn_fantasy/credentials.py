"""ESPN credential material and the seam that supplies it.

Credentials rotate through the owner's private chat while a client is alive
(ADR 0022), so the transport asks for them per request rather than capturing a
pair at construction. Staging, validation, and atomic replacement of the
protected bundle are separate responsibilities and are not implemented here.
"""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EspnCredentials:
    """The only two cookies ESPN Fantasy requires, and the only two ever sent."""

    swid: str
    espn_s2: str


type CredentialProvider = Callable[[], EspnCredentials]
