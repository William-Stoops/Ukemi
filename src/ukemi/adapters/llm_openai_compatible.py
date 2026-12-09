"""The ``Llm`` port on any OpenAI-compatible Chat Completions endpoint (spec 9.2).

Covers OpenAI, Mistral, vLLM, Ollama and internal gateways. The endpoint's native JSON-schema
structured output is used when it accepts it; when it refuses the ``response_format`` (HTTP 400),
the adapter falls back once and for all to plain JSON instructions carrying the schema. pydantic
validates the answer either way, with one repair call.

Logs carry the prompt id and version, model, tokens, cost, latency and outcome; never content.
"""

from __future__ import annotations

import json
import random
import time
from typing import TYPE_CHECKING, Any, Final

import httpx
from pydantic import BaseModel

from ukemi.adapters._llm_common import (
    RawAnswer,
    Repair,
    complete_with_repair,
    conversation,
    http_error,
    provider_schema,
    send_with_retries,
)
from ukemi.domain.costs import TokenUsage, cost_eur
from ukemi.domain.errors import ProviderError

if TYPE_CHECKING:
    from collections.abc import Callable

    from ukemi.domain.costs import Prices
    from ukemi.ports.llm import Completion, RenderedPrompt

DEFAULT_TIMEOUT_S: Final = 120.0
_DECLINED: Final = frozenset({"content_filter"})


class OpenAICompatibleLlm:
    """``Llm`` implementation for Chat Completions endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        prices: Prices,
        api_key: str = "",
        timeout_s: float = DEFAULT_TIMEOUT_S,
        reasoning_effort: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        """Configure the client.

        Args:
            base_url: Root of the API, ``ai.base_url`` (for example ``https://host/v1``).
            model: Model identifier from ``ai.model``.
            prices: EUR prices from ``ai.price_eur_per_mtok``.
            api_key: Bearer token; empty for a keyless local endpoint (spec 6.3).
            timeout_s: Per-request timeout (spec 9.2: 120 seconds).
            reasoning_effort: ``ai.reasoning_effort``, sent as is when set; ``"none"`` turns
                off the reasoning of a thinking model on Ollama.
            transport: httpx transport, for tests.
            sleep: Waiting function between retries, for tests.
            jitter: Random fraction added to backoff waits, for tests.
        """
        self._model = model
        self._prices = prices
        self._sleep = sleep
        self._jitter = jitter
        self._json_schema = True
        self._reasoning_effort = reasoning_effort
        headers = {"authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers=headers,
            timeout=timeout_s,
            transport=transport,
        )

    def complete[T: BaseModel](
        self,
        prompt: RenderedPrompt,
        output_model: type[T],
        *,
        temperature: float,
        max_output_tokens: int,
    ) -> Completion[T]:
        """Ask once, and repair once if the answer does not validate.

        Raises:
            ProviderError: HTTP error, content filter, truncation, or an answer that does not
                validate after the repair call. ``cost_eur`` holds what was spent.
        """
        schema = provider_schema(output_model)
        name = output_model.__name__

        def call(repair: Repair | None) -> RawAnswer:
            return self._call(prompt, repair, name, schema, temperature, max_output_tokens)

        return complete_with_repair(prompt, output_model, self._prices, call)

    def _request(
        self,
        prompt: RenderedPrompt,
        repair: Repair | None,
        name: str,
        schema: dict[str, Any],
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        system = prompt.system
        if not self._json_schema:
            system += (
                "\n\nAnswer with one JSON object and nothing else. It must match this JSON "
                f"Schema:\n{json.dumps(schema, sort_keys=True)}"
            )
        if prompt.context:
            system = f"{prompt.context}\n\n{system}"  # shared prefix first, for prefix caching
        request: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, *conversation(prompt.user, repair)],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self._reasoning_effort is not None:
            request["reasoning_effort"] = self._reasoning_effort
        if self._json_schema:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": name, "schema": schema, "strict": True},
            }
        return request

    def _post(self, request: dict[str, Any]) -> httpx.Response:
        return send_with_retries(
            lambda: self._client.post("chat/completions", json=request),
            sleep=self._sleep,
            jitter=self._jitter,
        )

    def _call(
        self,
        prompt: RenderedPrompt,
        repair: Repair | None,
        name: str,
        schema: dict[str, Any],
        temperature: float,
        max_tokens: int,
    ) -> RawAnswer:
        def request() -> dict[str, Any]:
            return self._request(prompt, repair, name, schema, temperature, max_tokens)

        response = self._post(request())
        if response.status_code == httpx.codes.BAD_REQUEST and self._json_schema:
            # Maybe no native structured output here: try plain JSON instructions once, and
            # keep them for later calls only if that works.
            self._json_schema = False
            retry = self._post(request())
            if retry.status_code != httpx.codes.OK:
                self._json_schema = True
                raise http_error(response)
            response = retry
        if response.status_code != httpx.codes.OK:
            raise http_error(response)
        return self._answer(response.json())

    def _answer(self, body: dict[str, Any]) -> RawAnswer:
        usage = _usage(body.get("usage") or {})
        choices = body.get("choices") or [{}]
        choice = choices[0] if isinstance(choices[0], dict) else {}
        message = choice.get("message") or {}
        finish = choice.get("finish_reason")
        if finish in _DECLINED or message.get("refusal"):
            raise ProviderError(
                "the model declined (content filter or refusal)",
                retryable=False,
                cost_eur=cost_eur(usage, self._prices),
            )
        if finish == "length":
            raise ProviderError(
                "the answer was cut at max_tokens",
                retryable=False,
                cost_eur=cost_eur(usage, self._prices),
            )
        return RawAnswer(
            str(message.get("content") or ""), str(body.get("model") or self._model), usage
        )


def _usage(raw: dict[str, Any]) -> TokenUsage:
    details = raw.get("prompt_tokens_details") or {}
    cached = int(details.get("cached_tokens") or 0)
    prompt_tokens = int(raw.get("prompt_tokens") or 0)
    return TokenUsage(
        input_tokens=max(0, prompt_tokens - cached),
        output_tokens=int(raw.get("completion_tokens") or 0),
        cache_read_input_tokens=cached,
    )
