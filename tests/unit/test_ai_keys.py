"""Which key goes to which host: a provider's key never leaves for another host (Q-32)."""

from __future__ import annotations

from urllib.parse import urlsplit

import pytest

from tests.fakes import ServedModels
from tests.unit.test_ai_catalog import BASE
from ukemi.config import parse_config
from ukemi.domain.errors import ConfigError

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


GATEWAYS = [
    "{provider: openai, base_url: 'https://gateway.example/v1'}",
    f"{{provider: anthropic, {PRICED}, base_url: 'https://gateway.example'}}",
]
COMPATIBLE_AT_OPENAI = (
    f"{{provider: openai_compatible, base_url: 'https://api.openai.com/v1', {PRICED}}}"
)


@pytest.mark.parametrize("ai", [*GATEWAYS, COMPATIBLE_AT_OPENAI])
def test_a_provider_s_key_never_leaves_for_another_url(monkeypatch, ai):
    hosts_keys = sent(monkeypatch, ai, "sk-ukemi")
    assert {key for _, key in hosts_keys} == {"sk-ukemi"}


@pytest.mark.parametrize("ai", GATEWAYS)
def test_a_provider_on_another_url_without_ukemi_s_key_sends_nothing(monkeypatch, ai):
    # Its provider's key is set, and stays home: the run stops before any request.
    with pytest.raises(ConfigError, match=r"no API key for ai: \w+: set UKEMI_LLM_API_KEY$"):
        sent(monkeypatch, ai)


def test_a_compatible_server_may_go_without_a_key(monkeypatch):
    assert {key for _, key in sent(monkeypatch, COMPATIBLE_AT_OPENAI)} == {""}


@pytest.mark.parametrize(
    ("ai", "variables"),
    [
        ("openai", "UKEMI_LLM_API_KEY or OPENAI_API_KEY"),
        (f"{{provider: anthropic, {PRICED}}}", "UKEMI_LLM_API_KEY or ANTHROPIC_API_KEY"),
    ],
)
def test_a_provider_without_a_key_fails_before_any_request(monkeypatch, ai, variables):
    from ukemi.cli import _llm

    for name in (*KEYS, "UKEMI_LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ConfigError, match=f"set {variables}$"):
        _llm(parse_config(f"{BASE}\nai: {ai}\n"))


def test_the_ai_client_is_built_once_per_process(monkeypatch):
    # `drill new` draws again: a second read would find the key gone from the environment.
    from ukemi.cli import _shared_llm, _State

    monkeypatch.setattr(_State, "llms", {})
    built = []
    monkeypatch.setattr("ukemi.cli.OpenAICompatibleLlm", lambda **kwargs: built.append(kwargs))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    config = parse_config(f"{BASE}\nai: openai\n")
    assert _shared_llm(config) is _shared_llm(config)
    assert [kwargs["api_key"] for kwargs in built] == ["sk-openai"]


def test_ukemi_s_key_comes_first_for_a_named_provider(monkeypatch):
    assert sent(monkeypatch, "openai", "sk-ukemi") == [("api.openai.com", "sk-ukemi")]
