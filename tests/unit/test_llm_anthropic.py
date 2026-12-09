"""The Anthropic adapter against a scripted HTTP transport: no network, no real key."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from pydantic import BaseModel, Field

from ukemi.adapters._llm_common import provider_schema
from ukemi.adapters.llm_anthropic import API_VERSION, FALLBACK_BETA, AnthropicLlm
from ukemi.domain.costs import Prices
from ukemi.domain.errors import ConfigError, ProviderError
from ukemi.ports.llm import RenderedPrompt

SECRET_CONTEXT = "CONTEXT_CANARY_91f2"
PROMPT = RenderedPrompt(
    id="P2", version=3, system="Write tests.", user="Idea: cap refunds.", context=SECRET_CONTEXT
)


class HiddenTestsAnswer(BaseModel):
    files: dict[str, str]
    fail_to_pass: list[str] = Field(min_length=3)


GOOD = {"files": {"tests/_ukemi/test_a.py": "x"}, "fail_to_pass": ["a", "b", "c"]}


def message(payload, *, stop="end_turn", model="claude-opus-5-5", usage=None):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return httpx.Response(
        200,
        json={
            "model": model,
            "stop_reason": stop,
            "stop_details": {"category": "cyber"} if stop == "refusal" else None,
            "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}],
            "usage": usage
            or {
                "input_tokens": 1000,
                "output_tokens": 200,
                "cache_read_input_tokens": 500,
                "cache_creation_input_tokens": None,
            },
        },
    )


class Server:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        answer = self.responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def body(self, index=0):
        return json.loads(self.requests[index].content)


def adapter(server, model="claude-opus-5-5", **kwargs):
    waits = kwargs.pop("waits", [])
    return AnthropicLlm(
        api_key="sk-test-secret",
        model=model,
        prices=Prices(3.0, 15.0),
        transport=httpx.MockTransport(server),
        sleep=waits.append,
        jitter=lambda: 0.0,
        **kwargs,
    )


def test_request_shape_and_validated_completion():
    server = Server(message(GOOD))
    completion = adapter(server, effort="high").complete(
        PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=4000
    )
    assert completion.output.fail_to_pass == ["a", "b", "c"]
    assert completion.model == "claude-opus-5-5"
    assert completion.usage.cache_read_input_tokens == 500
    assert completion.cost_eur == pytest.approx((1000 * 3 + 0.1 * 500 * 3 + 200 * 15) / 1e6)
    request = server.requests[0]
    assert request.url.path == "/v1/messages"
    assert request.headers["x-api-key"] == "sk-test-secret"
    assert request.headers["anthropic-version"] == API_VERSION
    assert request.headers["anthropic-beta"] == FALLBACK_BETA
    body = server.body()
    assert body["system"][0] == {
        "type": "text",
        "text": SECRET_CONTEXT,
        "cache_control": {"type": "ephemeral"},
    }
    assert body["system"][1]["text"] == "Write tests."
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert "temperature" not in body
    assert body["max_tokens"] == 4000


def test_models_without_server_side_fallback_send_none():
    server = Server(message(GOOD, model="claude-haiku-5-5"))
    adapter(server, model="claude-haiku-5-5").complete(
        PROMPT, HiddenTestsAnswer, temperature=0, max_output_tokens=10
    )
    assert "fallbacks" not in server.body()
    assert "anthropic-beta" not in server.requests[0].headers


def test_schema_is_strict_and_keeps_only_supported_keywords():
    schema = provider_schema(HiddenTestsAnswer)
    assert schema["additionalProperties"] is False
    assert "minItems" not in json.dumps(schema)


def test_the_repair_call_shows_the_rejected_answer_then_the_problems():
    rejected = {"files": {}, "fail_to_pass": ["a"]}
    server = Server(message(rejected), message(GOOD))
    completion = adapter(server).complete(
        PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10
    )
    assert completion.output.fail_to_pass == ["a", "b", "c"]
    assert completion.repair_calls == 1
    request, answer, problems = server.body(1)["messages"]
    assert [m["role"] for m in (request, answer, problems)] == ["user", "assistant", "user"]
    assert request == server.body(0)["messages"][0]
    assert json.loads(answer["content"]) == rejected
    assert "fail_to_pass" in problems["content"]
    assert "rejected" in problems["content"]
    assert completion.usage.input_tokens == 2000


def test_second_invalid_answer_fails_and_reports_the_cost():
    server = Server(message("not json"), message("still not json"))
    with pytest.raises(ProviderError, match="repair") as raised:
        adapter(server).complete(PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10)
    assert raised.value.cost_eur > 0
    assert not raised.value.retryable
    assert raised.value.repair_calls == 1
    assert "Invalid JSON" in str(raised.value)  # the problems, never the answer itself
    assert "still not json" not in str(raised.value)


@pytest.mark.parametrize(
    ("stop", "reason"), [("refusal", "declined"), ("max_tokens", "max_tokens")]
)
def test_refusals_and_truncations_fail_without_retry(stop, reason):
    server = Server(message(GOOD, stop=stop))
    with pytest.raises(ProviderError, match=reason) as raised:
        adapter(server).complete(PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10)
    assert raised.value.cost_eur > 0
    assert len(server.requests) == 1


def test_retries_429_and_5xx_honouring_retry_after():
    waits: list[float] = []
    server = Server(
        httpx.Response(429, headers={"retry-after": "7"}, json={}),
        httpx.Response(529, json={"error": {"type": "overloaded_error"}}),
        message(GOOD),
    )
    adapter(server, waits=waits).complete(
        PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10
    )
    assert waits == [7.0, 2.0]


def test_timeouts_are_retried_twice_then_fail():
    waits: list[float] = []
    timeout = httpx.ReadTimeout("slow")
    server = Server(timeout, timeout, timeout)
    with pytest.raises(ProviderError, match="timed out") as raised:
        adapter(server, waits=waits).complete(
            PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10
        )
    assert raised.value.retryable
    assert waits == [1.0, 2.0]


def test_client_errors_are_not_retried_and_never_echo_the_key():
    server = Server(
        httpx.Response(
            400, json={"error": {"type": "invalid_request_error", "message": "bad schema"}}
        )
    )
    with pytest.raises(
        ProviderError, match="HTTP 400 \\(invalid_request_error\\): bad schema"
    ) as raised:
        adapter(server).complete(PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10)
    assert "sk-test-secret" not in str(raised.value)
    assert len(server.requests) == 1


def test_logs_carry_metadata_but_no_content(caplog):
    caplog.set_level(logging.DEBUG, logger="ukemi.ai")
    server = Server(message(GOOD))
    adapter(server).complete(PROMPT, HiddenTestsAnswer, temperature=0.2, max_output_tokens=10)
    assert "prompt=P2 v3" in caplog.text
    for forbidden in (SECRET_CONTEXT, "cap refunds", "tests/_ukemi/test_a.py", "sk-test-secret"):
        assert forbidden not in caplog.text


@pytest.mark.parametrize(("key", "effort"), [("", None), ("k", "extreme")])
def test_bad_settings_are_configuration_errors(key, effort):
    with pytest.raises(ConfigError):
        AnthropicLlm(api_key=key, model="m", prices=Prices(1, 1), effort=effort)
