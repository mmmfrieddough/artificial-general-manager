"""ESPN Fantasy league-API integration.

The package's own API is semantic and normalized (`NFR-MNT-010`), so the raw
transport is deliberately not re-exported here.
"""

from .credentials import CredentialProvider, EspnCredentials

__all__ = ["CredentialProvider", "EspnCredentials"]
