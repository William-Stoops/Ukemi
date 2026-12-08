from decimal import Decimal

import pytest

from shop.pricing import bulk_unit_price, is_free_shipping, line_total, price_with_vat, round_cents


def test_round_cents_half_up():
    assert round_cents(Decimal("1.005")) == Decimal("1.01")


def test_price_with_standard_vat():
    """A standard-rate price includes 20% VAT."""
    assert price_with_vat(Decimal("10")) == Decimal("12.00")


def test_price_with_reduced_vat():
    assert price_with_vat(Decimal("10"), "reduced") == Decimal("10.55")


def test_negative_price_is_rejected():
    with pytest.raises(ValueError):
        price_with_vat(Decimal("-1"))


def test_unknown_category_is_rejected():
    with pytest.raises(KeyError):
        price_with_vat(Decimal("1"), "luxury")


def test_no_bulk_discount_below_ten():
    assert bulk_unit_price(Decimal("2"), 9) == Decimal("2")


def test_bulk_discount_from_ten_items():
    """Ten items or more get 5% off."""
    assert bulk_unit_price(Decimal("2"), 10) == Decimal("1.90")


def test_bulk_discount_from_fifty_items():
    assert bulk_unit_price(Decimal("2"), 50) == Decimal("1.80")


def test_zero_quantity_is_rejected():
    with pytest.raises(ValueError):
        bulk_unit_price(Decimal("2"), 0)


def test_line_total_combines_bulk_and_vat():
    assert line_total(Decimal("2"), 10) == Decimal("22.80")


@pytest.mark.parametrize(("total", "member", "free"), [("25", True, True), ("24.99", True, False), ("50", False, True), ("49.99", False, False)])
def test_free_shipping_thresholds(total, member, free):
    assert is_free_shipping(Decimal(total), member) is free
