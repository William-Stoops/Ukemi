from decimal import Decimal

from shop.discounts import apply_code, best_code, normalize


def test_codes_are_case_insensitive():
    assert normalize("  welcome10 ") == "WELCOME10"


def test_percent_code():
    assert apply_code(Decimal("100"), "WELCOME10") == Decimal("90.00")


def test_fixed_code():
    assert apply_code(Decimal("30"), "FIVEOFF") == Decimal("25")


def test_fixed_code_needs_a_minimum_total():
    """A fixed discount needs a total of at least 20."""
    assert apply_code(Decimal("19.99"), "FIVEOFF") == Decimal("19.99")


def test_fixed_code_at_the_minimum_total():
    assert apply_code(Decimal("20"), "FIVEOFF") == Decimal("15")


def test_unknown_code_changes_nothing():
    assert apply_code(Decimal("30"), "NOPE") == Decimal("30")


def test_best_code_picks_the_lowest_total():
    assert best_code(Decimal("100"), ["FIVEOFF", "HALF", "WELCOME10"]) == "HALF"


def test_best_code_is_none_when_nothing_helps():
    assert best_code(Decimal("10"), ["FIVEOFF", "NOPE"]) is None
