"""The AI catalog Ukemi ships: what ``ai: openai`` and the other short forms stand for.

``.ukemi.yml`` names a provider, ``ai: openai``, or a self-hosted OpenAI-compatible server,
``ai: {url: ...}``; it names no model. Each provider entry of ``ai_catalog.json`` gives the
URL, the default model and why the bench chose it, the dated prices and their source, the
reasoning effort, the timeout and the usual variable of the API key. Every value is checked
against the provider's own documentation before it is added, and a provider the bench has not
measured has no default model: its users name one. Any value can still be set in the file.
"""

from __future__ import annotations

from datetime import date
from functools import cache
from importlib import resources
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

CATALOG_FILE: Final = "ai_catalog.json"


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CatalogPrices(_Entry):
    """EUR per million tokens; provider prices in USD are counted as EUR, which overstates."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)


class ProviderEntry(_Entry):
    """One provider: where to call it, with which model by default, at what price."""

    base_url: str
    key_variable: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    model: str | None
    model_chosen_by: str | None
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] | None
    timeout_seconds: int = Field(ge=10, le=1800)
    price_eur_per_mtok: CatalogPrices | None
    prices_as_of: date | None
    prices_source: str | None

    def defaults(self) -> dict[str, object]:
        """The ``ai`` keys this entry fills when the file leaves them out."""
        found: dict[str, object] = {
            "base_url": self.base_url,
            "timeout_seconds": self.timeout_seconds,
        }
        if self.model is not None:
            found["model"] = self.model
        if self.reasoning_effort is not None:
            found["reasoning_effort"] = self.reasoning_effort
        if self.price_eur_per_mtok is not None:
            found["price_eur_per_mtok"] = self.price_eur_per_mtok.model_dump()
        return found


class SelfHosted(_Entry):
    """Defaults for ``ai: {url: ...}``: slow local hardware, no price, a context to check."""

    timeout_seconds: int = Field(ge=10, le=1800)
    price_eur_per_mtok: CatalogPrices
    # The context pack alone is up to 60,000 characters; a smaller window cuts the prompt
    # without an error on most servers.
    min_context_tokens: int = Field(ge=1)

    def defaults(self) -> dict[str, object]:
        """The ``ai`` keys a self-hosted server gets when the file leaves them out."""
        return {
            "timeout_seconds": self.timeout_seconds,
            "price_eur_per_mtok": self.price_eur_per_mtok.model_dump(),
        }


class Catalog(_Entry):
    """``ai_catalog.json``: versioned by the date of its last checked change."""

    version: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    providers: dict[str, ProviderEntry]  # keyed by the name ``ai.provider`` takes
    self_hosted: SelfHosted


@cache
def catalog() -> Catalog:
    """The catalog shipped with this release."""
    raw = resources.files("ukemi").joinpath(CATALOG_FILE).read_text(encoding="utf-8")
    return Catalog.model_validate_json(raw)
