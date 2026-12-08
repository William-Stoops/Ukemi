"""Logging setup: readable locally, JSON in CI, with a redaction filter (spec 13.2)."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

_REDACTED: Final = "[redacted]"


class RedactionFilter(logging.Filter):
    """Replaces known secret values in every log record."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """Start with ``secrets``; more can be added with ``add``."""
        super().__init__()
        self._secrets: set[str] = {s for s in secrets if s}

    def add(self, secret: str) -> None:
        """Register one more value to redact."""
        if secret:
            self._secrets.add(secret)

    def filter(self, record: logging.LogRecord) -> bool:
        """Render the message, then redact it."""
        message = record.getMessage()
        for secret in self._secrets:
            message = message.replace(secret, _REDACTED)
        record.msg = message
        record.args = None
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        """Format as JSON with level, logger and message."""
        return json.dumps(
            {"level": record.levelname, "logger": record.name, "message": record.getMessage()}
        )


def configure(*, verbose: bool, ci: bool) -> RedactionFilter:
    """Configure the root logger once and return its redaction filter."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter() if ci else logging.Formatter("%(levelname)s %(message)s"))
    redaction = RedactionFilter()
    handler.addFilter(redaction)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    return redaction
