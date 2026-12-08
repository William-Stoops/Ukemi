"""A shopping cart."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from shop.pricing import is_free_shipping, line_total

SHIPPING_FEE = Decimal("4.90")
MAX_LINES = 20


@dataclass
class Line:
    sku: str
    unit: Decimal
    quantity: int
    category: str = "standard"


@dataclass
class Cart:
    member: bool = False
    lines: list[Line] = field(default_factory=list)

    def add(self, sku: str, unit: Decimal, quantity: int = 1, category: str = "standard") -> None:
        """Add a line, or increase the quantity of an existing line for the same sku."""
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        for line in self.lines:
            if line.sku == sku:
                line.quantity += quantity
                return
        if len(self.lines) >= MAX_LINES:
            raise OverflowError("a cart holds at most 20 lines")
        self.lines.append(Line(sku, unit, quantity, category))

    def remove(self, sku: str) -> None:
        """Remove every line of a sku; unknown skus are ignored."""
        self.lines = [line for line in self.lines if line.sku != sku]

    def subtotal(self) -> Decimal:
        """Sum of the gross line totals."""
        return sum((line_total(l.unit, l.quantity, l.category) for l in self.lines), Decimal("0"))

    def shipping(self) -> Decimal:
        """Shipping fee, waived above the free-shipping threshold."""
        if not self.lines:
            return Decimal("0")
        return Decimal("0") if is_free_shipping(self.subtotal(), self.member) else SHIPPING_FEE

    def total(self) -> Decimal:
        """What the customer pays."""
        return self.subtotal() + self.shipping()

    def item_count(self) -> int:
        """Number of items, all lines together."""
        return sum(line.quantity for line in self.lines)
