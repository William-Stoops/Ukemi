"""The words every view of the report shares: counts, numbers, dates and lists.

English whatever the computer's locale (ADR-012), with real agreement: `1 person`, `2 people`.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

THIN_SPACE: Final = "\N{THIN SPACE}"
HALF: Final = 0.5
MONTH_NAMES: Final = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
PAIR: Final = 2


def count(number: int, singular: str, plural: str | None = None) -> str:
    """``1 module``, ``2 modules``; ``plural`` for irregular nouns (``1 person``, ``2 people``)."""
    return f"{number} {singular if number == 1 else plural or singular + 's'}"


def thousands(number: int) -> str:
    """``12480`` as ``12 480``, with a thin space."""
    return f"{number:,}".replace(",", THIN_SPACE)


def percent(share: float) -> int:
    """A share as a whole percentage, rounded half up."""
    return math.floor(share * 100 + HALF)


def long_date(when: datetime) -> str:
    """``11 December 2026``."""
    return f"{when.day} {MONTH_NAMES[when.month - 1]} {when.year}"


def short_date(when: datetime, now: datetime) -> str:
    """``9 Dec``, or ``9 Dec 2025`` when the year is not that of the report."""
    day = f"{when.day} {MONTH_NAMES[when.month - 1][:3]}"
    return day if when.year == now.year else f"{day} {when.year}"


def either(names: Sequence[str], noun: str) -> str:
    """``{a}``, ``{a} or {b}``, or ``{k} {noun}`` from 3."""
    if len(names) <= PAIR:
        return " or ".join(names)
    return f"{len(names)} {noun}"


def both(names: Sequence[str], *, shown: int = 3) -> str:
    """``{a}``, ``{a} and {b}``, ``{a}, {b} and {c}``, or ``{a}, {b} and {k} more``."""
    if len(names) <= 1:
        return "".join(names)
    if len(names) <= shown:
        return f"{', '.join(names[:-1])} and {names[-1]}"
    return f"{', '.join(names[: shown - 1])} and {len(names) - shown + 1} more"


def months_ago(now: datetime, months: int) -> datetime:
    """The first day of the month ``months`` before the month of ``now``, at midnight."""
    year, month = now.year, now.month - months
    while month < 1:
        year, month = year - 1, month + 12
    return now.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
