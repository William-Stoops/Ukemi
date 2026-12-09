import pytest
from pydantic import BaseModel

from tests.fakes import Repaired, ScriptedLlm
from ukemi.application.ai import BudgetedLlm
from ukemi.domain.costs import Prices
from ukemi.domain.errors import BudgetExceededError, ProviderError
from ukemi.ports.llm import RenderedPrompt


class Idea(BaseModel):
    title: str


PROMPT = RenderedPrompt(id="P1", version=1, system="s", user="u", context="c" * 400)


def test_charges_real_costs_and_keeps_a_ledger_without_content():
    llm = BudgetedLlm(
        ScriptedLlm([{"title": "a"}, {"title": "b"}], cost_eur=0.2), 1.0, Prices(3.0, 15.0), "m"
    )
    assert llm.complete(PROMPT, Idea, temperature=0.7, max_output_tokens=1000).output.title == "a"
    llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=1000)
    assert llm.spent_eur == pytest.approx(0.4)
    assert [(c.prompt_id, c.ok) for c in llm.calls] == [("P1", True), ("P1", True)]
    assert "c" * 400 not in repr(llm.calls)


def test_refuses_a_call_the_budget_cannot_cover_before_sending():
    inner = ScriptedLlm([{"title": "a"}])
    llm = BudgetedLlm(inner, 0.001, Prices(3.0, 15.0), "m")
    with pytest.raises(BudgetExceededError):
        llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=10_000)
    assert inner.prompts == []


def test_failed_calls_are_charged_too():
    llm = BudgetedLlm(
        ScriptedLlm([ProviderError("declined", retryable=False, cost_eur=0.3)]),
        1.0,
        Prices(3.0, 15.0),
        "m",
    )
    with pytest.raises(ProviderError):
        llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=100)
    assert llm.spent_eur == pytest.approx(0.3)
    assert llm.calls[0].ok is False


def test_repair_calls_are_counted_for_the_run_report():
    failed = ProviderError("did not validate", retryable=False, cost_eur=0.1, repair_calls=1)
    inner = ScriptedLlm([{"title": "a"}, Repaired({"title": "b"}), failed])
    llm = BudgetedLlm(inner, 1.0, Prices(3.0, 15.0), "m")
    llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=10)
    assert llm.repair_calls == 0
    llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=10)
    with pytest.raises(ProviderError):
        llm.complete(PROMPT, Idea, temperature=0.2, max_output_tokens=10)
    assert llm.repair_calls == 2
    assert [c.repair_calls for c in llm.calls] == [0, 1, 1]
