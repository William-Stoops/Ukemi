"""The AI catalog shipped with Ukemi, and what the short forms of ``ai`` expand to (Q-32)."""

from __future__ import annotations

import pytest

from tests.fakes import ServedModels
from tests.unit.test_config import MINIMAL
from ukemi.ai_catalog import catalog
from ukemi.application.ai_setup import choose_served_model
from ukemi.config import parse_config
from ukemi.domain.errors import ConfigError, ProviderError
from ukemi.ports.llm import ServedModel

BASE = MINIMAL.split("\nai:")[0]


def ai(text):
    return parse_config(f"{BASE}\nai: {text}\n").ai


def test_every_default_model_comes_with_its_bench_dated_prices_and_their_source():
    entries = catalog().providers
    assert set(entries) == {"openai", "anthropic"}
    for entry in entries.values():
        assert entry.base_url.startswith("https://")
        if entry.model is not None:
            assert entry.model_chosen_by
            assert "bench" in entry.model_chosen_by
            assert entry.price_eur_per_mtok is not None
            assert entry.prices_as_of is not None
            assert entry.prices_source
            assert entry.prices_source.startswith("https://")


def test_a_provider_name_stands_for_its_catalog_entry():
    openai = ai("openai")
    assert (openai.provider, openai.model, str(openai.base_url)) == (
        "openai",
        "gpt-6-luna",
        "https://api.openai.com/v1",
    )
    assert (openai.reasoning_effort, openai.timeout_seconds) == ("low", 120)
    assert (openai.price_eur_per_mtok.input, openai.price_eur_per_mtok.output) == (0.10, 0.50)
    assert openai.key_variables == ("UKEMI_LLM_API_KEY", "OPENAI_API_KEY")


def test_every_catalog_value_can_be_set_in_the_file():
    tuned = ai("{provider: openai, timeout_seconds: 300, reasoning_effort: medium}")
    assert (tuned.model, tuned.timeout_seconds, tuned.reasoning_effort) == (
        "gpt-6-luna",
        300,
        "medium",
    )
    other = ai("{provider: openai, model: gpt-6-sol, price_eur_per_mtok: {input: 2, output: 8}}")
    assert (other.model, other.reasoning_effort, other.price_eur_per_mtok.input) == (
        "gpt-6-sol",
        None,  # the bench chose low for gpt-6-luna, not for another model
        2,
    )
    with pytest.raises(ConfigError, match="price_eur_per_mtok"):
        ai("{provider: openai, model: gpt-6-sol}")  # luna's prices never apply to another model


def test_a_provider_the_bench_has_not_measured_needs_its_model_named():
    with pytest.raises(ConfigError, match="no default model for anthropic"):
        ai("anthropic")
    named = ai("{provider: anthropic, model: m, price_eur_per_mtok: {input: 3, output: 15}}")
    assert (str(named.base_url), named.key_variables[1]) == (
        "https://api.anthropic.com/",
        "ANTHROPIC_API_KEY",
    )


def test_a_url_names_a_self_hosted_server_with_its_own_defaults():
    local = ai("{url: 'http://localhost:11434/v1'}")
    assert (local.provider, local.model, local.timeout_seconds) == ("openai_compatible", None, 900)
    assert local.price_eur_per_mtok.output == 0
    assert local.key_variables == ("UKEMI_LLM_API_KEY",)
    assert ai("{url: 'http://gpu:8000/v1', model: qwen3}").model == "qwen3"
    with pytest.raises(ConfigError, match="no provider or base_url"):
        ai("{url: 'http://localhost:11434/v1', provider: openai}")


def test_the_long_form_stays_valid_and_the_m2_keys_have_local_defaults():
    config = parse_config(MINIMAL)
    assert (config.ai.provider, config.ai.model) == ("anthropic", "m")
    bare = parse_config(f"{BASE.split('exercise_repository')[0]}\nai: openai\n")
    assert (bare.exercise_repository, bare.seal) == ("local/exercises", None)


def test_the_served_model_is_the_only_one_or_the_one_named():
    assert choose_served_model(None, ServedModels("gemma4:12b")).id == "gemma4:12b"
    assert choose_served_model("b", ServedModels("a", "b")).id == "b"
    with pytest.raises(ConfigError, match=r"serves 2 models \(a, b\): set ai.model"):
        choose_served_model(None, ServedModels("a", "b"))
    with pytest.raises(ConfigError, match="does not serve c; it serves: a, b"):
        choose_served_model("c", ServedModels("a", "b"))


def test_a_context_window_the_server_gives_is_checked():
    roomy = choose_served_model(None, ServedModels(ServedModel("q", 131_072)))
    assert roomy.context_tokens == 131_072
    with pytest.raises(ConfigError, match="context window of 4,096 tokens"):
        choose_served_model(None, ServedModels(ServedModel("q", 4_096)))
    assert choose_served_model(None, ServedModels("q")).context_tokens is None


def test_a_server_that_cannot_list_its_models_needs_the_model_named():
    down = ServedModels(error=ProviderError("cannot list the models", retryable=False))
    chosen = choose_served_model("q", down)
    assert (chosen.id, chosen.listed) == ("q", False)
    with pytest.raises(ConfigError, match=r"set ai\.model"):
        choose_served_model(None, down)
