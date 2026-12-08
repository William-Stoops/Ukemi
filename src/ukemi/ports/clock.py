"""Time and seeded randomness, passed in so the domain stays pure."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, TypeVar

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

T = TypeVar("T")


class Clock(Protocol):
    """Source of the current time."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware, in UTC."""
        ...


class Rng(Protocol):
    """A seeded pseudo-random stream."""

    def random(self) -> float:
        """Return the next number in [0, 1)."""
        ...

    def shuffled(self, items: Sequence[T]) -> list[T]:
        """Return a new list with the items in a seeded random order."""
        ...


class RandomSource(Protocol):
    """Creates seeded streams; the same seed always gives the same stream."""

    def stream(self, seed: int) -> Rng:
        """Return a stream seeded with ``seed``."""
        ...
