"""Prices, taxes and rounding."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

VAT_RATES = {"standard": Decimal("0.20"), "reduced": Decimal("0.055"), "zero": Decimal("0")}


def round_cents(amount: Decimal) -> Decimal:
    """Round to the cent, half up."""
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def price_with_vat(net: Decimal, category: str = "standard") -> Decimal:
    """Gross price of a net amount in a VAT category."""
    if net < 0:
        raise ValueError("a price cannot be negative")
    rate = VAT_RATES.get(category)
    if rate is None:
        raise KeyError(f"unknown VAT category: {category}")
    return round_cents(net * (1 + rate))


def bulk_unit_price(unit: Decimal, quantity: int) -> Decimal:
    """Unit price after the bulk discount: 5% from 10 items, 10% from 50 items."""
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    if quantity >= 50:
        return round_cents(unit * Decimal("0.90"))
    if quantity >= 10:
        return round_cents(unit * Decimal("0.95"))
    return unit


def line_total(unit: Decimal, quantity: int, category: str = "standard") -> Decimal:
    """Gross total of one order line."""
    unit_price = bulk_unit_price(unit, quantity)
    return price_with_vat(unit_price * quantity, category)


def is_free_shipping(total: Decimal, member: bool) -> bool:
    """Members ship free from 25, others from 50."""
    threshold = Decimal("25") if member else Decimal("50")
    return total >= threshold
