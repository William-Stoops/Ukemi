"""Parts shared by the AI adapters: output schemas, validation, retries (spec 9.2)."""

from __future__ import annotations

import copy
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

import httpx
from pydantic import BaseModel, ValidationError

from ukemi.domain.costs import TokenUsage, cost_eur
from ukemi.domain.errors import ProviderError
from ukemi.ports.llm import Completion

if TYPE_CHECKING:
    from collections.abc import Callable

    from ukemi.domain.costs import Prices
    from ukemi.ports.llm import RenderedPrompt

log = logging.getLogger("ukemi.ai")

MAX_RETRIES: Final = 2
BACKOFF_BASE_S: Final = 1.0
MAX_RETRY_AFTER_S: Final = 60.0
ERROR_MESSAGE_CHARS: Final = 200
# Keywords that provider-side JSON schema validation does not support; pydantic checks them
# client-side after parsing, so dropping them from the schema loses nothing.
_UNSUPPORTED_KEYWORDS: Final = frozenset(
    {
        "minLength",
        "maxLength",
        "pattern",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minItems",
        "maxItems",
        "uniqueItems",
        "default",
    }
)


class OutputInvalidError(Exception):
    """The answer does not validate; ``summary`` lists the problems without their values."""

    def __init__(self, summary: str) -> None:
        """Keep the summary for the repair call."""
        super().__init__(summary)
        self.summary = summary


def provider_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema of ``model`` in the strict form structured outputs accept.

    Every object gets ``additionalProperties: false`` and unsupported constraints are removed;
    the full pydantic validation still runs on the answer.
    """
    schema = copy.deepcopy(model.model_json_schema(mode="validation"))
    _strip(schema)
    return schema


def _strip(node: Any) -> None:  # noqa: ANN401 (walks arbitrary JSON)
    if isinstance(node, dict):
        for keyword in _UNSUPPORTED_KEYWORDS & node.keys():
            del node[keyword]
        if node.get("type") == "object":
            node["additionalProperties"] = False
        for value in node.values():
            _strip(value)
    elif isinstance(node, list):
        for item in node:
            _strip(item)


def parse_output[T: BaseModel](text: str, model: type[T]) -> T:
    """Validate the text of an answer as JSON against ``model``.

    Raises:
        OutputInvalidError: The text is not valid JSON for the model. The summary names the
            failing fields and reasons, never the offending values.
    """
    try:
        return model.model_validate_json(text)
    except ValidationError as err:
        problems = [
            f"{'.'.join(str(p) for p in error['loc']) or '<root>'}: {error['msg']}"
            for error in err.errors(include_url=False, include_input=False, include_context=False)
        ]
        raise OutputInvalidError("; ".join(problems[:20])) from err


def repair_request(user: str, summary: str) -> str:
    """The user message of the single repair call (spec 9.2)."""
    return (
        f"{user}\n\nYour previous answer was rejected because it did not match the required "
        f"schema: {summary}. Answer again, following the schema exactly."
    )


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return min(MAX_RETRY_AFTER_S, max(0.0, float(value))) if value else None
    except ValueError:
        return None


def _retryable_status(status: int) -> bool:
    return status == httpx.codes.TOO_MANY_REQUESTS or status >= httpx.codes.INTERNAL_SERVER_ERROR


def send_with_retries(
    send: Callable[[], httpx.Response],
    *,
    sleep: Callable[[float], None],
    jitter: Callable[[], float],
) -> httpx.Response:
    """Send a request, retrying at most twice on timeouts, HTTP 429 and 5xx.

    Waits follow exponential backoff with jitter, or the ``retry-after`` header when present.

    Raises:
        ProviderError: The last attempt still timed out or failed with a retryable status, or
            the connection failed for another reason.
    """
    for attempt in range(MAX_RETRIES + 1):
        wait = BACKOFF_BASE_S * 2**attempt + jitter()
        try:
            response = send()
        except httpx.TimeoutException as err:
            if attempt == MAX_RETRIES:
                raise ProviderError("the AI provider timed out", retryable=True) from err
            log.warning("AI call timed out, retry %d of %d", attempt + 1, MAX_RETRIES)
            sleep(wait)
            continue
        except httpx.TransportError as err:
            raise ProviderError(
                f"cannot reach the AI provider: {type(err).__name__}", retryable=True
            ) from err
        if not _retryable_status(response.status_code) or attempt == MAX_RETRIES:
            return response
        log.warning(
            "AI provider answered HTTP %d, retry %d of %d",
            response.status_code,
            attempt + 1,
            MAX_RETRIES,
        )
        retry_after = _retry_after(response)
        sleep(retry_after if retry_after is not None else wait)
    raise AssertionError("unreachable")  # pragma: no cover


@dataclass(frozen=True, slots=True)
class RawAnswer:
    """The text of one answer, before validation, with who answered and what it cost."""

    text: str
    model: str
    usage: TokenUsage


def add_usage(a: TokenUsage, b: TokenUsage) -> TokenUsage:
    """Sum two usages (a first answer and its repair)."""
    return TokenUsage(
        a.input_tokens + b.input_tokens,
        a.output_tokens + b.output_tokens,
        a.cache_creation_input_tokens + b.cache_creation_input_tokens,
        a.cache_read_input_tokens + b.cache_read_input_tokens,
    )


def complete_with_repair[T: BaseModel](
    prompt: RenderedPrompt,
    output_model: type[T],
    prices: Prices,
    call: Callable[[str], RawAnswer],
) -> Completion[T]:
    """Ask once with ``call(user)``, and once more with a repair message if needed (spec 9.2).

    Raises:
        ProviderError: The call failed, or the answer did not validate after the repair call.
            ``cost_eur`` holds everything spent, the first answer included.
    """
    started = time.monotonic()
    usage = TokenUsage(0, 0)
    user = prompt.user
    for attempt in ("first", "repair"):
        try:
            answer = call(user)
        except ProviderError as err:
            err.cost_eur += cost_eur(usage, prices)  # an earlier answer was billed too
            log.warning(
                "ai call prompt=%s v%d failed after %.1fs: %s",
                prompt.id,
                prompt.version,
                time.monotonic() - started,
                err,  # our own message: status, error type or finish reason, never content
            )
            raise
        usage = add_usage(usage, answer.usage)
        try:
            output = parse_output(answer.text, output_model)
        except OutputInvalidError as err:
            if attempt == "repair":
                _log(prompt, answer.model, usage, prices, started, "invalid")
                raise ProviderError(
                    "the answer did not validate after one repair call",
                    retryable=False,
                    cost_eur=cost_eur(usage, prices),
                ) from err
            user = repair_request(prompt.user, err.summary)
            continue
        _log(prompt, answer.model, usage, prices, started, "ok")
        return Completion(
            output=output,
            usage=usage,
            cost_eur=cost_eur(usage, prices),
            model=answer.model,
            latency_s=time.monotonic() - started,
        )
    raise AssertionError("unreachable")  # pragma: no cover


def _log(
    prompt: RenderedPrompt,
    model: str,
    usage: TokenUsage,
    prices: Prices,
    started: float,
    outcome: str,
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
        cost_eur(usage, prices),
        time.monotonic() - started,
        outcome,
    )


def http_error(response: httpx.Response) -> ProviderError:
    """A ``ProviderError`` naming the status and the provider's error type, never the key."""
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    error = payload.get("error") if isinstance(payload, dict) else None
    error = error if isinstance(error, dict) else {}
    kind = error.get("type") or error.get("code") or "unknown_error"
    message = str(error.get("message", ""))[:ERROR_MESSAGE_CHARS]
    return ProviderError(
        f"the AI provider answered HTTP {response.status_code} ({kind}): {message}",
        retryable=_retryable_status(response.status_code),
    )
