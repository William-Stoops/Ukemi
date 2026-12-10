"""The OpenAI-compatible adapter against a scripted HTTP transport: no network."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from pydantic import BaseModel

from ukemi.adapters.llm_openai_compatible import OpenAICompatibleLlm
from ukemi.domain.costs import Prices
from ukemi.domain.errors import ConfigError, ProviderError
from ukemi.ports.llm import RenderedPrompt

CONTEXT = "CONTEXT_CANARY_5d0e"
PROMPT = RenderedPrompt(
    id="P1", version=2, system="Propose ideas.", user="Module: refunds.", context=CONTEXT
)


class Ideas(BaseModel):
    titles: list[str]


def chat(content, *, finish="stop", refusal=None, usage=None, model="mistral-large"):
    return httpx.Response(
        200,
        json={
            "model": model,
            "choices": [
                {
                    "finish_reason": finish,
                    "message": {"role": "assistant", "content": content, "refusal": refusal},
                }
            ],
            "usage": usage
            or {
                "prompt_tokens": 1000,
                "completion_tokens": 100,
                "prompt_tokens_details": {"cached_tokens": 400},
            },
        },
    )


class Server:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        return self.responses.pop(0)

    def body(self, index=0):
        return json.loads(self.requests[index].content)


def adapter(server, **kwargs):
    return OpenAICompatibleLlm(
        base_url="https://llm.example/v1",
        model="mistral-large",
        prices=Prices(2.0, 6.0),
        transport=httpx.MockTransport(server),
        sleep=lambda _s: None,
        jitter=lambda: 0.0,
        **kwargs,
    )


def test_request_shape_and_completion():
    server = Server(chat('{"titles": ["a", "b"]}'))
    completion = adapter(server, api_key="sk-local").complete(
        PROMPT, Ideas, temperature=0.7, max_output_tokens=2000
    )
    assert completion.output.titles == ["a", "b"]
    assert completion.model == "mistral-large"
    assert (completion.usage.input_tokens, completion.usage.cache_read_input_tokens) == (600, 400)
    assert completion.cost_eur == pytest.approx((600 * 2 + 0.1 * 400 * 2 + 100 * 6) / 1e6)
    request = server.requests[0]
    assert str(request.url) == "https://llm.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-local"
    body = server.body()
    assert body["temperature"] == 0.7
    assert body["max_tokens"] == 2000
    assert body["messages"][0]["content"].startswith(CONTEXT)
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["response_format"]["json_schema"]["schema"]["additionalProperties"] is False


def test_no_reasoning_effort_is_sent_unless_configured():
    server = Server(chat('{"titles": []}'))
    adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert "reasoning_effort" not in server.body()


def test_the_configured_reasoning_effort_is_sent():
    # A thinking model spends max_tokens on its reasoning first; Ollama turns it off with "none".
    server = Server(chat('{"titles": []}'))
    llm = adapter(server, reasoning_effort="none")
    llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert server.body()["reasoning_effort"] == "none"


def test_keyless_endpoints_send_no_authorization():
    server = Server(chat('{"titles": []}'))
    adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert "authorization" not in server.requests[0].headers


def test_falls_back_to_plain_json_when_structured_output_is_refused_and_remembers_it():
    server = Server(
        httpx.Response(400, json={"error": {"message": "response_format not supported"}}),
        chat('{"titles": ["x"]}'),
        chat('{"titles": ["y"]}'),
    )
    llm = adapter(server)
    assert llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10).output.titles == ["x"]
    llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert "response_format" in server.body(0)
    assert "response_format" not in server.body(1)
    assert "JSON Schema" in server.body(1)["messages"][0]["content"]
    assert "response_format" not in server.body(2)


def test_a_persistent_400_is_reported_and_structured_output_kept():
    error = httpx.Response(
        400, json={"error": {"type": "invalid_model", "message": "no such model"}}
    )
    server = Server(error, error, chat('{"titles": []}'))
    llm = adapter(server)
    with pytest.raises(ProviderError, match="HTTP 400 \\(invalid_model\\)"):
        llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert "response_format" in server.body(2)


def refused(param, code="unsupported_parameter"):
    # OpenAI's shape: the error names the parameter it refuses.
    return httpx.Response(
        400,
        json={
            "error": {
                "message": f"Unsupported parameter: '{param}' is not supported with this model.",
                "type": "invalid_request_error",
                "param": param,
                "code": code,
            }
        },
    )


def test_reasoning_models_get_max_completion_tokens_and_their_default_temperature():
    # OpenAI's reasoning models refuse max_tokens and any temperature but their default (Q-30).
    server = Server(
        refused("max_tokens"),
        refused("temperature", code="unsupported_value"),
        chat('{"titles": ["x"]}'),
        chat('{"titles": ["y"]}'),
    )
    llm = adapter(server)
    assert llm.complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10).output.titles == ["x"]
    assert "max_completion_tokens" not in server.body(0)
    assert server.body(1)["max_completion_tokens"] == 10
    assert "max_tokens" not in server.body(1)
    assert "temperature" not in server.body(2)
    assert "response_format" in server.body(2)  # structured output kept
    llm.complete(PROMPT, Ideas, temperature=0.7, max_output_tokens=20)
    assert server.body(3)["max_completion_tokens"] == 20  # remembered, no new 400
    assert "temperature" not in server.body(3)
    assert len(server.requests) == 4


def test_another_refused_parameter_is_reported_without_dropping_structured_output():
    server = Server(refused("reasoning_effort", code="unsupported_value"))
    with pytest.raises(ProviderError, match=r"HTTP 400 .*reasoning_effort"):
        adapter(server, reasoning_effort="none").complete(
            PROMPT, Ideas, temperature=0.2, max_output_tokens=10
        )
    assert len(server.requests) == 1


def test_repair_then_success_shows_the_rejected_answer():
    server = Server(chat('{"wrong": 1}'), chat('{"titles": ["ok"]}'))
    completion = adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert completion.output.titles == ["ok"]
    assert completion.repair_calls == 1
    messages = server.body(1)["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[:2] == server.body(0)["messages"]
    assert messages[2]["content"] == '{"wrong": 1}'
    assert "rejected" in messages[3]["content"]


def test_a_first_valid_answer_needs_no_repair():
    server = Server(chat('{"titles": ["ok"]}'))
    completion = adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert completion.repair_calls == 0
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (chat("{}", finish="content_filter"), "declined"),
        (chat(None, refusal="I can't help with that."), "declined"),
        (chat('{"titles": [', finish="length"), "max_tokens"),
    ],
)
def test_filters_refusals_and_truncation_fail_without_retry(response, reason):
    server = Server(response)
    with pytest.raises(ProviderError, match=reason) as raised:
        adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert not raised.value.retryable
    assert raised.value.cost_eur > 0


def test_logs_carry_no_content(caplog):
    caplog.set_level(logging.DEBUG, logger="ukemi.ai")
    server = Server(chat('{"titles": ["secret title"]}'))
    adapter(server, api_key="sk-local").complete(
        PROMPT, Ideas, temperature=0.2, max_output_tokens=10
    )
    assert "prompt=P1 v2" in caplog.text
    for forbidden in (CONTEXT, "refunds", "secret title", "sk-local"):
        assert forbidden not in caplog.text


def test_a_failed_call_is_logged_too_without_content(caplog):
    # Without this line a cut answer left no trace in the terminal: the candidate just vanished.
    caplog.set_level(logging.INFO, logger="ukemi.ai")
    server = Server(chat('{"titles": ["secret title"', finish="length"))
    with pytest.raises(ProviderError):
        adapter(server).complete(PROMPT, Ideas, temperature=0.2, max_output_tokens=10)
    assert "prompt=P1 v2" in caplog.text
    assert "cut at max_tokens" in caplog.text
    for forbidden in (CONTEXT, "refunds", "secret title"):
        assert forbidden not in caplog.text


@pytest.mark.parametrize("status", [401, 403])
def test_refused_credentials_end_the_run_without_quoting_the_provider(status):
    # A provider may echo part of the key in its message; a missing key must not cost a run.
    leaky = httpx.Response(
        status,
        json={"error": {"type": "invalid_request_error", "message": "Bad key: sk-ab****wxyz"}},
    )
    server = Server(leaky)
    with pytest.raises(ConfigError, match="UKEMI_LLM_API_KEY") as caught:
        adapter(server, api_key="sk-abcdwxyz").complete(
            PROMPT, Ideas, temperature=0.2, max_output_tokens=10
        )
    assert "sk-" not in str(caught.value)
    assert len(server.requests) == 1


def test_the_models_of_a_server_and_their_context_windows():
    from ukemi.adapters.llm_openai_compatible import OpenAICompatibleModels

    def listing(request):
        assert request.url.path == "/v1/models"
        assert request.headers["authorization"] == "Bearer sk-local"
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "qwen3", "max_model_len": 32_768},
                    {"id": "router/q", "context_length": 131_072},
                    {"id": "gemma4:12b", "owned_by": "library"},
                    {"object": "model"},
                ]
            },
        )

    directory = OpenAICompatibleModels(
        base_url="https://llm.example/v1",
        api_key="sk-local",
        transport=httpx.MockTransport(listing),
    )
    assert [(m.id, m.context_tokens) for m in directory.models()] == [
        ("qwen3", 32_768),
        ("router/q", 131_072),
        ("gemma4:12b", None),
    ]


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(401, json={}), ConfigError),
        (httpx.Response(404, json={}), ProviderError),
        (httpx.Response(200, json={"data": "none"}), ProviderError),
        (httpx.Response(200, text="<html>"), ProviderError),
    ],
)
def test_a_server_that_does_not_list_its_models(response, error):
    from ukemi.adapters.llm_openai_compatible import OpenAICompatibleModels

    directory = OpenAICompatibleModels(
        base_url="https://llm.example/v1", transport=httpx.MockTransport(lambda _: response)
    )
    with pytest.raises(error):
        directory.models()
