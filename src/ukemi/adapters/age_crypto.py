"""age (X25519) through pyrage (ADR-005)."""

from __future__ import annotations

import pyrage

from ukemi.domain.errors import ConfigError, SecurityViolationError
from ukemi.ports.crypto import KeyPair


class AgeCrypto:
    """Seals and unseals with age; errors never include key material."""

    def generate(self) -> KeyPair:
        """Create a new X25519 key pair in memory."""
        identity = pyrage.x25519.Identity.generate()
        return KeyPair(public=str(identity.to_public()), secret=str(identity))

    def seal(self, plaintext: bytes, recipient: str) -> bytes:
        """Encrypt for one recipient.

        Raises:
            ConfigError: The recipient is not a valid age X25519 public key.
        """
        try:
            parsed = pyrage.x25519.Recipient.from_str(recipient)
        except pyrage.RecipientError as err:
            raise ConfigError("seal.public_key is not a valid age recipient") from err
        result: bytes = pyrage.encrypt(plaintext, [parsed])
        return result

    def unseal(self, ciphertext: bytes, identity: str) -> bytes:
        """Decrypt with one identity.

        Raises:
            ConfigError: The identity is malformed.
            SecurityViolationError: The seal does not decrypt with this identity (wrong key or
                tampered file).
        """
        try:
            parsed = pyrage.x25519.Identity.from_str(identity)
        except pyrage.IdentityError as err:
            raise ConfigError("the age private key is malformed") from err
        try:
            result: bytes = pyrage.decrypt(ciphertext, [parsed])
        except pyrage.DecryptError as err:
            raise SecurityViolationError("the seal does not decrypt with the judge key") from err
        return result
