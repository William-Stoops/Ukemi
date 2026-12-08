"""Discount codes."""

from __future__ import annotations

from decimal import Decimal

from shop.pricing import round_cents

CODES = {
    "WELCOME10": ("percent", Decimal("10")),
    "FIVEOFF": ("fixed", Decimal("5")),
    "HALF": ("percent", Decimal("50")),
}
MIN_TOTAL_FOR_FIXED = Decimal("20")


def normalize(code: str) -> str:
    """Codes are case-insensitive and ignore surrounding spaces."""
    return code.strip().upper()


def apply_code(total: Decimal, code: str) -> Decimal:
    """Total after applying a discount code; unknown codes change nothing."""
    entry = CODES.get(normalize(code))
    if entry is None:
        return total
    kind, value = entry
    if kind == "percent":
        return round_cents(total * (Decimal("100") - value) / Decimal("100"))
    if total < MIN_TOTAL_FOR_FIXED:
        return total
    return max(Decimal("0"), total - value)


def best_code(total: Decimal, codes: list[str]) -> str | None:
    """The code giving the lowest total, or None if no code helps."""
    best = None
    best_total = total
    for code in codes:
        candidate = apply_code(total, code)
        if candidate < best_total:
            best, best_total = code, candidate
    return best
