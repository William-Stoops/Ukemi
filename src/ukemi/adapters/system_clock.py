"""System clock and seeded random streams."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Sequence

T = TypeVar("T")


class SystemClock:
    """The real clock, in UTC."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware, in UTC, truncated to the second."""
        return datetime.now(UTC).replace(microsecond=0)


class _RandomStream:
    def __init__(self, seed: int) -> None:
        # Not used for security: selection must be reproducible from a public seed (spec 7.1).
        self._random = random.Random(seed)  # noqa: S311

    def random(self) -> float:
        return self._random.random()

    def shuffled(self, items: Sequence[T]) -> list[T]:
        copy = list(items)
        self._random.shuffle(copy)
        return copy


class SeededRandomSource:
    """``random.Random`` streams: the same seed always gives the same sequence."""

    def stream(self, seed: int) -> _RandomStream:
        """Return a new stream seeded with ``seed``."""
        return _RandomStream(seed)
