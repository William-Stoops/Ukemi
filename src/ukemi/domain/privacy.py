"""Pseudonyms for result records (spec 8.3, step 10; SEC-14)."""

from __future__ import annotations

import hashlib
import hmac
from typing import Final

PSEUDONYM_PREFIX: Final = "hmac:"
PSEUDONYM_HEX_CHARS: Final = 16
MIN_SALT_BYTES: Final = 32


def pseudonym(salt: bytes, login: str) -> str:
    """Return ``hmac:`` plus the first 16 hex characters of HMAC-SHA256(salt, login).

    GitHub logins are case-insensitive, so the login is lower-cased first.

    Raises:
        ValueError: The salt is shorter than 32 bytes or the login is empty.
    """
    if len(salt) < MIN_SALT_BYTES:
        raise ValueError("the pseudonym salt must hold at least 32 bytes")
    if not login:
        raise ValueError("empty login")
    digest = hmac.new(salt, login.lower().encode(), hashlib.sha256).hexdigest()
    return PSEUDONYM_PREFIX + digest[:PSEUDONYM_HEX_CHARS]
