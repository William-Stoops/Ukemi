"""Parts shared by the AI adapters: output schemas, validation, retries (spec 9.2)."""

from __future__ import annotations

import copy
import logging
from typing import TYPE_CHECKING, Any, Final

import httpx
from pydantic import BaseModel, ValidationError

from ukemi.domain.errors import ProviderError

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("ukemi.ai")

MAX_RETRIES: Final = 2
BACKOFF_BASE_S: Final = 1.0
MAX_RETRY_AFTER_S: Final = 60.0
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
