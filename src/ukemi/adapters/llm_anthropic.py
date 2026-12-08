"""The ``Llm`` port on the Anthropic Messages API, through httpx (spec 9.2, ADR-007).

- Structured outputs (``output_config.format``) constrain the answer to the output model's
  JSON Schema; pydantic validates it again, and one repair call is allowed.
- The context pack is the first system block, marked for prompt caching, so the calls of a
  run reuse it.
- Sampling parameters are not sent: current Claude models and API version 2026-10-21 reject
  ``temperature``, so the spec's temperatures apply to OpenAI-compatible endpoints only
  (docs/spec-questions.md, Q-19). ``output_config.effort`` is the depth control here.
- On the models that support it, a server-side fallback answers when a safety classifier
  declines; the model that actually answered is reported in ``Completion.model``.
- Logs carry the prompt id and version, model, tokens, cost, latency and outcome; never the
  content of a prompt or an answer.
"""

from __future__ import annotations

import logging
import random
import time
from typing import TYPE_CHECKING, Any, Final

import httpx
from pydantic import BaseModel

from ukemi.adapters._llm_common import (
    OutputInvalidError,
    parse_output,
    provider_schema,
    repair_request,
    send_with_retries,
)
from ukemi.domain.costs import TokenUsage, cost_eur
from ukemi.domain.errors import ConfigError, ProviderError
from ukemi.ports.llm import Completion

if TYPE_CHECKING:
    from collections.abc import Callable

    from ukemi.domain.costs import Prices
    from ukemi.ports.llm import RenderedPrompt

log = logging.getLogger("ukemi.ai")

API_URL: Final = "https://api.anthropic.com"
API_VERSION: Final = "2026-10-21"
FALLBACK_BETA: Final = "server-side-fallback-2026-07-01"
FALLBACK_MODELS: Final = frozenset(
    {
        "claude-fable-5-2",
        "claude-fable-5-1",
        "claude-opus-5-5",
        "claude-opus-5",
        "claude-sonnet-5-5",
    }
)
DEFAULT_TIMEOUT_S: Final = 120.0
EFFORTS: Final = frozenset({"low", "medium", "high", "xhigh", "max"})
_ERROR_MESSAGE_CHARS: Final = 200


class AnthropicLlm:
    """``Llm`` implementation for the Anthropic Messages API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        prices: Prices,
        base_url: str = API_URL,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        effort: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        """Configure the client.

        Args:
            api_key: The client's key; sent in a header, never logged.
            model: Model identifier from ``ai.model``.
            prices: EUR prices from ``ai.price_eur_per_mtok``.
            base_url: API root, for a gateway or tests.
            timeout_s: Per-request timeout (spec 9.2: 120 seconds).
            effort: ``output_config.effort``; None keeps the model's default.
            transport: httpx transport, for tests.
            sleep: Waiting function between retries, for tests.
            jitter: Random fraction added to backoff waits, for tests.

        Raises:
            ConfigError: The key is empty or the effort is unknown.
        """
        if not api_key:
            raise ConfigError("the AI key is empty: set UKEMI_LLM_API_KEY")
        if effort is not None and effort not in EFFORTS:
            raise ConfigError(f"unknown effort {effort!r}")
        self._model = model
        self._prices = prices
        self._effort = effort
        self._sleep = sleep
        self._jitter = jitter
        headers = {"x-api-key": api_key, "anthropic-version": API_VERSION}
        if model in FALLBACK_MODELS:
            headers["anthropic-beta"] = FALLBACK_BETA
        self._client = httpx.Client(
            base_url=base_url, headers=headers, timeout=timeout_s, transport=transport
        )

    def complete[T: BaseModel](
        self,
        prompt: RenderedPrompt,
        output_model: type[T],
        *,
        temperature: float,  # noqa: ARG002 (rejected by current Claude models, see module doc)
        max_output_tokens: int,
    ) -> Completion[T]:
        """Ask once, and repair once if the answer does not validate.

        Raises:
            ProviderError: HTTP error, refusal, truncation, or an answer that does not
                validate after the repair call. ``cost_eur`` holds what was spent.
        """
        started = time.monotonic()
        schema = provider_schema(output_model)
        usage = TokenUsage(0, 0)
        user = prompt.user
        for attempt in ("first", "repair"):
            try:
                body, model, call_usage = self._call(prompt, user, schema, max_output_tokens)
            except ProviderError as err:
                err.cost_eur += cost_eur(usage, self._prices)  # the first answer was billed too
                raise
            usage = _add(usage, call_usage)
            try:
                output = parse_output(_text(body), output_model)
            except OutputInvalidError as err:
                if attempt == "repair":
                    self._log(prompt, model, usage, started, "invalid")
                    raise ProviderError(
                        "the answer did not validate after one repair call",
                        retryable=False,
                        cost_eur=cost_eur(usage, self._prices),
                    ) from err
                user = repair_request(prompt.user, err.summary)
                continue
            self._log(prompt, model, usage, started, "ok")
            return Completion(
                output=output,
                usage=usage,
                cost_eur=cost_eur(usage, self._prices),
                model=model,
                latency_s=time.monotonic() - started,
            )
        raise AssertionError("unreachable")  # pragma: no cover

    def _request(
        self, prompt: RenderedPrompt, user: str, schema: dict[str, Any], max_tokens: int
    ) -> dict[str, Any]:
        system: list[dict[str, Any]] = []
        if prompt.context:
            system.append(
                {"type": "text", "text": prompt.context, "cache_control": {"type": "ephemeral"}}
            )
        system.append({"type": "text", "text": prompt.system})
        output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        if self._effort is not None:
            output_config["effort"] = self._effort
        request: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": output_config,
        }
        if self._model in FALLBACK_MODELS:
            request["fallbacks"] = "default"
        return request

    def _call(
        self, prompt: RenderedPrompt, user: str, schema: dict[str, Any], max_tokens: int
    ) -> tuple[dict[str, Any], str, TokenUsage]:
        request = self._request(prompt, user, schema, max_tokens)
        response = send_with_retries(
            lambda: self._client.post("/v1/messages", json=request),
            sleep=self._sleep,
            jitter=self._jitter,
        )
        if response.status_code != httpx.codes.OK:
            raise _http_error(response)
        body: dict[str, Any] = response.json()
        usage = _usage(body.get("usage") or {})
        model = str(body.get("model") or self._model)
        stop = body.get("stop_reason")
        if stop == "refusal":
            details = body.get("stop_details") or {}
            raise ProviderError(
                f"the model declined (category: {details.get('category')})",
                retryable=False,
                cost_eur=cost_eur(usage, self._prices),
            )
        if stop == "max_tokens":
            raise ProviderError(
                "the answer was cut at max_tokens",
                retryable=False,
                cost_eur=cost_eur(usage, self._prices),
            )
        return body, model, usage

    def _log(
        self, prompt: RenderedPrompt, model: str, usage: TokenUsage, started: float, outcome: str
    ) -> None:
        log.info(
            "ai call prompt=%s v%d model=%s in=%d out=%d cache_read=%d cost_eur=%.4f "
            "latency_s=%.1f outcome=%s",
            prompt.id,
            prompt.version,
            model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_input_tokens,
            cost_eur(usage, self._prices),
            time.monotonic() - started,
            outcome,
        )


def _text(body: dict[str, Any]) -> str:
    return "".join(
        str(block.get("text", ""))
        for block in body.get("content") or []
        if block.get("type") == "text"
    )


def _usage(raw: dict[str, Any]) -> TokenUsage:
    return TokenUsage(
        input_tokens=int(raw.get("input_tokens") or 0),
        output_tokens=int(raw.get("output_tokens") or 0),
        cache_creation_input_tokens=int(raw.get("cache_creation_input_tokens") or 0),
        cache_read_input_tokens=int(raw.get("cache_read_input_tokens") or 0),
    )


def _add(a: TokenUsage, b: TokenUsage) -> TokenUsage:
    return TokenUsage(
        a.input_tokens + b.input_tokens,
        a.output_tokens + b.output_tokens,
        a.cache_creation_input_tokens + b.cache_creation_input_tokens,
        a.cache_read_input_tokens + b.cache_read_input_tokens,
    )


def _http_error(response: httpx.Response) -> ProviderError:
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    kind = error.get("type", "unknown_error")
    message = str(error.get("message", ""))[:_ERROR_MESSAGE_CHARS]
    retryable = response.status_code == httpx.codes.TOO_MANY_REQUESTS or response.status_code >= 500  # noqa: PLR2004
    return ProviderError(
        f"the AI provider answered HTTP {response.status_code} ({kind}): {message}",
        retryable=retryable,
    )
