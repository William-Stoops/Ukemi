"""The AI budget of a run, enforced around any ``Llm`` (spec 9.2, NFR-03).

Before each call, a worst-case estimate must fit what remains of ``ai.budget_eur``; after it,
the real cost is charged, including the cost of calls that failed. The ledger feeds the run
report (cost per stage, H7) without keeping any prompt or answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import BaseModel

from ukemi.domain.costs import Budget, Prices, estimate_eur
from ukemi.domain.errors import ProviderError

if TYPE_CHECKING:
    from ukemi.ports.llm import Completion, Llm, RenderedPrompt


@dataclass(frozen=True, slots=True)
class CallRecord:
    """What one AI call cost; no content."""

    prompt_id: str
    prompt_version: int
    model: str
    input_tokens: int
    output_tokens: int
    cost_eur: float
    ok: bool
    repair_calls: int = 0


class BudgetedLlm:
    """An ``Llm`` that refuses calls the remaining budget cannot cover."""

    def __init__(self, llm: Llm, budget_eur: float, prices: Prices, model: str) -> None:
        """Wrap ``llm`` with a budget of ``budget_eur`` for the whole run."""
        self._llm = llm
        self._budget = Budget(budget_eur)
        self._prices = prices
        self._model = model
        self._calls: list[CallRecord] = []

    @property
    def spent_eur(self) -> float:
        """Total spent so far, failed calls included."""
        return self._budget.spent_eur

    @property
    def repair_calls(self) -> int:
        """Repair calls made so far (spec 9.2), failed calls included."""
        return sum(call.repair_calls for call in self._calls)

    @property
    def calls(self) -> tuple[CallRecord, ...]:
        """Every call made through this wrapper, in order."""
        return tuple(self._calls)

    def complete[T: BaseModel](
        self,
        prompt: RenderedPrompt,
        output_model: type[T],
        *,
        temperature: float,
        max_output_tokens: int,
    ) -> Completion[T]:
        """Check the estimate, call, then charge the real cost.

        Raises:
            BudgetExceededError: The estimate does not fit; nothing is sent.
            ProviderError: The call failed; its cost is charged before re-raising.
        """
        self._budget.require(estimate_eur(prompt.size_chars, max_output_tokens, self._prices))
        try:
            completion = self._llm.complete(
                prompt, output_model, temperature=temperature, max_output_tokens=max_output_tokens
            )
        except ProviderError as err:
            self._budget = self._budget.charge(err.cost_eur)
            self._calls.append(
                CallRecord(
                    prompt.id,
                    prompt.version,
                    self._model,
                    0,
                    0,
                    err.cost_eur,
                    ok=False,
                    repair_calls=err.repair_calls,
                )
            )
            raise
        self._budget = self._budget.charge(completion.cost_eur)
        self._calls.append(
            CallRecord(
                prompt.id,
                prompt.version,
                completion.model,
                completion.usage.input_tokens,
                completion.usage.output_tokens,
                completion.cost_eur,
                ok=True,
                repair_calls=completion.repair_calls,
            )
        )
        return completion
