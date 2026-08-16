"""ESPN Fantasy league-API integration.

The package's own API is semantic and normalized, so the raw transport is
deliberately not re-exported here: a caller asks for a league's settings, not
for a URL.
"""

from .credentials import CredentialProvider, EspnCredentials

__all__ = ["CredentialProvider", "EspnCredentials"]
