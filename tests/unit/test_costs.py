import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.costs import Budget, Prices, TokenUsage, cost_eur, estimate_eur
from ukemi.domain.errors import BudgetExceededError

PRICES = Prices(input=3.0, output=15.0)


def test_cost_counts_cache_writes_and_reads():
    usage = TokenUsage(
        1_000_000, 100_000, cache_creation_input_tokens=1_000_000, cache_read_input_tokens=1_000_000
    )
    assert cost_eur(usage, PRICES) == pytest.approx(3.0 + 1.5 + 3.75 + 0.3)


def test_estimate_uses_four_characters_per_token_and_full_output():
    assert estimate_eur(4_000_000, 0, PRICES) == pytest.approx(3.0)
    assert estimate_eur(0, 1_000_000, PRICES) == pytest.approx(15.0)
    assert estimate_eur(1, 0, PRICES) > 0  # rounds up


def test_budget_refuses_what_does_not_fit():
    budget = Budget(1.0).charge(0.75)
    assert budget.remaining_eur == pytest.approx(0.25)
    budget.require(0.25)
    with pytest.raises(BudgetExceededError, match=r"ai\.budget_eur"):
        budget.require(0.26)
    with pytest.raises(ValueError, match="negative"):
        budget.charge(-1)


@given(st.lists(st.floats(0, 0.5), max_size=20))
def test_remaining_never_goes_negative(charges):
    budget = Budget(1.0)
    for amount in charges:
        budget = budget.charge(amount)
    assert budget.remaining_eur >= 0
