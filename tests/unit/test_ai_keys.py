"""Which key goes to which host: a provider's key never leaves for another host (Q-32)."""

from __future__ import annotations

from urllib.parse import urlsplit

import pytest

from tests.fakes import ServedModels
from tests.unit.test_ai_catalog import BASE
from ukemi.config import parse_config

KEYS = {"OPENAI_API_KEY": "sk-openai", "ANTHROPIC_API_KEY": "sk-ant"}
HOME = {"sk-openai": "api.openai.com", "sk-ant": "api.anthropic.com"}
PRICED = "model: m, price_eur_per_mtok: {input: 1, output: 2}"


def sent(monkeypatch, ai, ukemi_key=None):
    """(host, key) of every HTTP client ``_llm`` builds, with both provider keys set."""
    from ukemi.cli import _llm

    for name, value in KEYS.items():
        monkeypatch.setenv(name, value)
    if ukemi_key is None:
        monkeypatch.delenv("UKEMI_LLM_API_KEY", raising=False)
    else:
        monkeypatch.setenv("UKEMI_LLM_API_KEY", ukemi_key)
    clients = []

    def record(result=None):
        def build(**kwargs):
            clients.append((urlsplit(kwargs["base_url"]).hostname, kwargs["api_key"]))
            return result

        return build

    monkeypatch.setattr("ukemi.cli.OpenAICompatibleLlm", record())
    monkeypatch.setattr("ukemi.cli.AnthropicLlm", record())
    monkeypatch.setattr("ukemi.cli.OpenAICompatibleModels", record(ServedModels("m")))
    _llm(parse_config(f"{BASE}\nai: {ai}\n"))
    for host, key in clients:  # whatever the case, a provider's key stays with its provider
        assert key not in HOME or host == HOME[key]
    return clients


def test_ai_openai_reads_openai_s_key_for_openai_only(monkeypatch):
    assert sent(monkeypatch, "openai") == [("api.openai.com", "sk-openai")]


def test_ai_anthropic_reads_anthropic_s_key_for_anthropic_only(monkeypatch):
    clients = sent(monkeypatch, f"{{provider: anthropic, {PRICED}}}")
    assert clients == [("api.anthropic.com", "sk-ant")]


@pytest.mark.parametrize("ukemi_key", [None, "sk-ukemi"])
def test_a_self_hosted_server_gets_ukemi_s_key_only(monkeypatch, ukemi_key):
    clients = sent(monkeypatch, "{url: 'http://localhost:11434/v1'}", ukemi_key)
    assert clients == [("localhost", ukemi_key or "")] * 2  # its /models, then its model


@pytest.mark.parametrize(
    "ai",
    [
        "{provider: openai, base_url: 'https://gateway.example/v1'}",
        f"{{provider: anthropic, {PRICED}, base_url: 'https://gateway.example'}}",
        f"{{provider: openai_compatible, base_url: 'https://api.openai.com/v1', {PRICED}}}",
    ],
)
@pytest.mark.parametrize("ukemi_key", [None, "sk-ukemi"])
def test_a_provider_s_key_never_leaves_for_another_url(monkeypatch, ai, ukemi_key):
    hosts_keys = sent(monkeypatch, ai, ukemi_key)
    assert {key for _, key in hosts_keys} == {ukemi_key or ""}


def test_ukemi_s_key_comes_first_for_a_named_provider(monkeypatch):
    assert sent(monkeypatch, "openai", "sk-ukemi") == [("api.openai.com", "sk-ukemi")]
