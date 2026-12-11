"""The AI provider (spec 9.1).

The AI never gets tools, never browses and never executes anything: it returns text that the
adapter parses into a pydantic model. Everything it produces is untrusted input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel

if TYPE_CHECKING:
    from ukemi.domain.costs import TokenUsage


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    """A prompt ready to send.

    Attributes:
        id: Prompt identifier, for example ``P1``.
        version: Prompt version (spec 9.3); recorded in the seal for reproducibility.
        context: Repository content shared by every call of a run (the context pack), sent
            first so providers that cache prompt prefixes can reuse it. Empty when unused.
        system: Instructions of this prompt.
        user: The request of this prompt.
    """

    id: str
    version: int
    system: str
    user: str
    context: str = field(default="", repr=False)

    @property
    def size_chars(self) -> int:
        """Characters sent, used to estimate the cost before the call."""
        return len(self.context) + len(self.system) + len(self.user)


@dataclass(frozen=True, slots=True)
class Completion[T: BaseModel]:
    """A validated answer and what it cost.

    Attributes:
        output: The answer, validated against the requested model.
        usage: Tokens billed, repair call included.
        cost_eur: Cost in EUR at the configured prices.
        model: Model that actually answered (it can differ after a server-side fallback).
        latency_s: Wall-clock time of the call, retries and repair included.
        repair_calls: Repair calls needed to get a valid answer (0 or 1, spec 9.2), so the
            bench can tell first-answer yield from yield after repair (Q-29).
    """

    output: T
    usage: TokenUsage
    cost_eur: float
    model: str
    latency_s: float
    repair_calls: int = 0


class Llm(Protocol):
    """Completes a prompt into a validated pydantic model."""

    def complete[T: BaseModel](
        self,
        prompt: RenderedPrompt,
        output_model: type[T],
        *,
        temperature: float,
        max_output_tokens: int,
    ) -> Completion[T]:
        """Send the prompt and return the validated answer.

        Raises:
            ProviderError: The provider failed, refused, or returned an answer that did not
                validate even after one repair call.
        """
        ...


@dataclass(frozen=True, slots=True)
class ServedModel:
    """A model a self-hosted server lists on ``/v1/models``."""

    id: str
    context_tokens: int | None  # None when the server does not say


class ModelDirectory(Protocol):
    """The models an OpenAI-compatible server serves."""

    def models(self) -> tuple[ServedModel, ...]:
        """List them.

        Raises:
            ProviderError: The server cannot be reached or does not list its models.
            ConfigError: The server refused the credentials.
        """
        ...
