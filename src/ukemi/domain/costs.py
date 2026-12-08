"""Cost accounting and the per-run AI budget (spec 9.2, NFR-03).

Prices are configured in EUR per million tokens (``ai.price_eur_per_mtok``). Cache writes cost
1.25 times the input price and cache reads 0.1 times, the multipliers of prompt caching.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ukemi.domain.errors import BudgetExceededError

TOKENS_PER_MILLION: Final = 1_000_000
CHARS_PER_TOKEN: Final = 4
CACHE_WRITE_FACTOR: Final = 1.25
CACHE_READ_FACTOR: Final = 0.1


@dataclass(frozen=True, slots=True)
class Prices:
    """EUR per million tokens."""

    input: float
    output: float


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Tokens billed for one call."""

    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


def cost_eur(usage: TokenUsage, prices: Prices) -> float:
    """Actual cost of one call."""
    input_cost = (
        usage.input_tokens
        + CACHE_WRITE_FACTOR * usage.cache_creation_input_tokens
        + CACHE_READ_FACTOR * usage.cache_read_input_tokens
    ) * prices.input
    return (input_cost + usage.output_tokens * prices.output) / TOKENS_PER_MILLION


def estimate_eur(prompt_chars: int, max_output_tokens: int, prices: Prices) -> float:
    """Worst-case cost of a call before making it.

    Input tokens are estimated as characters divided by 4 (spec 9.2); output is counted at
    ``max_output_tokens`` so that a call that fits the estimate cannot overspend by much.
    """
    input_tokens = -(-prompt_chars // CHARS_PER_TOKEN)
    return (input_tokens * prices.input + max_output_tokens * prices.output) / TOKENS_PER_MILLION


@dataclass(frozen=True, slots=True)
class Budget:
    """What a run may still spend on AI calls."""

    limit_eur: float
    spent_eur: float = 0.0

    @property
    def remaining_eur(self) -> float:
        """Money left, never negative."""
        return max(0.0, self.limit_eur - self.spent_eur)

    def require(self, estimate: float) -> None:
        """Refuse a call whose estimate does not fit what remains.

        Raises:
            BudgetExceededError: The estimate exceeds the remaining budget.
        """
        if estimate > self.remaining_eur:
            raise BudgetExceededError(
                f"an AI call estimated at {estimate:.4f} EUR exceeds the "
                f"{self.remaining_eur:.4f} EUR left of ai.budget_eur"
            )

    def charge(self, amount: float) -> Budget:
        """Return the budget after spending ``amount``."""
        if amount < 0:
            raise ValueError("a cost cannot be negative")
        return Budget(self.limit_eur, self.spent_eur + amount)
