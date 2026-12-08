from decimal import Decimal

import pytest

from shop.cart import Cart


def test_empty_cart_costs_nothing():
    assert Cart().total() == Decimal("0")


def test_adding_same_sku_merges_lines():
    cart = Cart()
    cart.add("A", Decimal("1"), 2)
    cart.add("A", Decimal("1"), 3)
    assert len(cart.lines) == 1
    assert cart.item_count() == 5


def test_adding_zero_quantity_is_rejected():
    with pytest.raises(ValueError):
        Cart().add("A", Decimal("1"), 0)


def test_cart_limits_lines():
    cart = Cart()
    for index in range(20):
        cart.add(f"sku{index}", Decimal("1"))
    with pytest.raises(OverflowError):
        cart.add("one-more", Decimal("1"))


def test_remove_drops_the_sku():
    cart = Cart()
    cart.add("A", Decimal("1"))
    cart.add("B", Decimal("1"))
    cart.remove("A")
    assert [line.sku for line in cart.lines] == ["B"]


def test_small_cart_pays_shipping():
    cart = Cart()
    cart.add("A", Decimal("10"))
    assert cart.total() == Decimal("16.90")


def test_member_ships_free_from_25():
    cart = Cart(member=True)
    cart.add("A", Decimal("25"))
    assert cart.shipping() == Decimal("0")


class TestTotals:
    def test_subtotal_sums_lines(self):
        cart = Cart()
        cart.add("A", Decimal("10"))
        cart.add("B", Decimal("5"), 2)
        assert cart.subtotal() == Decimal("24.00")

    def test_large_cart_ships_free(self):
        cart = Cart()
        cart.add("A", Decimal("50"))
        assert cart.total() == Decimal("60.00")
