"""Sealing hidden tests (age, X25519) and keeping secrets out of reach (ADR-005)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class KeyPair:
    """An age recipient and its identity. The identity never appears in ``repr``."""

    public: str
    secret: str = field(repr=False)


class Crypto(Protocol):
    """Encrypts seals for a recipient and decrypts them with an identity."""

    def generate(self) -> KeyPair:
        """Create a new key pair in memory."""
        ...

    def seal(self, plaintext: bytes, recipient: str) -> bytes:
        """Encrypt ``plaintext`` for ``recipient`` (``age1...``)."""
        ...

    def unseal(self, ciphertext: bytes, identity: str) -> bytes:
        """Decrypt with ``identity`` (``AGE-SECRET-KEY-1...``)."""
        ...
