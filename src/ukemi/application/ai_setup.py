"""The model a self-hosted server answers with, and whether its context window is long enough.

``ai: {url: ...}`` names a server, not a model (Q-32): Ukemi reads ``/v1/models``. One model
served is the one used; several need ``ai.model`` to pick one; a model named in the file must
be among them. When the server gives a context window, one shorter than the catalog's minimum
stops the run, since most servers cut a prompt that does not fit without saying so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ukemi.ai_catalog import catalog
from ukemi.domain.errors import ConfigError, ProviderError

if TYPE_CHECKING:
    from ukemi.ports.llm import ModelDirectory


@dataclass(frozen=True, slots=True)
class ChosenModel:
    """The model to call, and its context window if the server told it."""

    id: str
    context_tokens: int | None
    listed: bool  # False when the server could not list its models


def choose_served_model(configured: str | None, directory: ModelDirectory) -> ChosenModel:
    """Pick the model of a self-hosted server from what it lists.

    Raises:
        ConfigError: No model can be picked, the named one is not served, or its context
            window is too short.
    """
    try:
        served = directory.models()
    except ProviderError as err:
        if configured is None:
            raise ConfigError(f"{err}: set ai.model to the model the server serves") from err
        return ChosenModel(configured, None, listed=False)
    names = ", ".join(model.id for model in served) or "none"
    if configured is None:
        if len(served) != 1:
            raise ConfigError(f"the server serves {len(served)} models ({names}): set ai.model")
        chosen = served[0]
    else:
        found = [model for model in served if model.id == configured]
        if not found:
            raise ConfigError(f"the server does not serve {configured}; it serves: {names}")
        chosen = found[0]
    minimum = catalog().self_hosted.min_context_tokens
    if chosen.context_tokens is not None and chosen.context_tokens < minimum:
        raise ConfigError(
            f"{chosen.id} has a context window of {chosen.context_tokens:,} tokens; Ukemi needs "
            f"{minimum:,}: raise it on the server"
        )
    return ChosenModel(chosen.id, chosen.context_tokens, listed=True)
