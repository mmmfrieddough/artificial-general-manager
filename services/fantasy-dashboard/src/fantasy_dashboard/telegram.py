"""Verify a Telegram Mini App launch without holding the bot token."""

import json
from base64 import b64decode
from dataclasses import dataclass
from time import time
from urllib.parse import parse_qsl

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# Telegram's production key for third-party Mini App validation.
_TELEGRAM = Ed25519PublicKey.from_public_bytes(
    bytes.fromhex("e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d")
)
_MAX_AGE = 24 * 3600


@dataclass(frozen=True)
class TelegramOwner:
    bot_id: int
    user_id: int

    def __post_init__(self) -> None:
        if self.bot_id <= 0 or self.user_id <= 0:
            raise ValueError("The dashboard needs a bot id and an owner id")

    def remaining(self, authorization: str) -> float:
        """Seconds left on an authenticated launch, or zero if rejected."""
        scheme, _, raw = authorization.partition(" ")
        if scheme.lower() != "tma" or not raw or len(raw) > 8192:
            return 0
        try:
            pairs = parse_qsl(
                raw,
                keep_blank_values=True,
                strict_parsing=True,
                errors="strict",
                max_num_fields=32,
            )
            fields = dict(pairs)
            if len(fields) != len(pairs):
                return 0
            signature = fields.pop("signature")
            fields.pop("hash", None)
            # Telegram signs the decoded fields as one line per pair. Keep the
            # JSON exactly as received, and reject ambiguous line boundaries.
            lines = [f"{self.bot_id}:WebAppData"]
            for key, value in sorted(fields.items()):
                if not key.isidentifier() or "\n" in value or "\r" in value:
                    return 0
                lines.append(f"{key}={value}")
            _TELEGRAM.verify(
                b64decode(
                    signature + "=" * (-len(signature) % 4),
                    altchars=b"-_",
                    validate=True,
                ),
                "\n".join(lines).encode(),
            )
            age = time() - int(fields["auth_date"])
            if not 0 <= age < _MAX_AGE:
                return 0
            user = json.loads(fields["user"])
            if (
                isinstance(user, dict)
                and type(user.get("id")) is int
                and user["id"] == self.user_id
            ):
                return _MAX_AGE - age
            return 0
        except (InvalidSignature, KeyError, ValueError, RecursionError):
            return 0
