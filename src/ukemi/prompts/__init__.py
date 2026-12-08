"""Versioned prompts P1 to P7 (spec 9.3): templates, output models and call settings.

Each prompt lives in ``prompts/<name>/v<N>.md.j2`` with a ``system`` and a ``user`` block; its
output model is in ``schema.py``. A wording change creates a new version; old versions stay so
past exercises remain reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from jinja2 import Environment, PackageLoader, StrictUndefined
from pydantic import BaseModel

from ukemi.ports.llm import RenderedPrompt
from ukemi.prompts.schema import HiddenTests, ProposedChanges, ReferenceEdits


@dataclass(frozen=True, slots=True)
class PromptSpec:
    """Identity and call settings of one prompt version (temperatures: spec 9.2)."""

    id: str
    name: str
    version: int
    output_model: type[BaseModel]
    temperature: float
    max_output_tokens: int


PROMPTS: Final[dict[str, PromptSpec]] = {
    "P1": PromptSpec("P1", "propose_changes", 1, ProposedChanges, 0.7, 8_000),
    "P2": PromptSpec("P2", "write_hidden_tests", 1, HiddenTests, 0.2, 16_000),
    "P3": PromptSpec("P3", "write_reference", 1, ReferenceEdits, 0.2, 16_000),
}

_ENV: Final = Environment(
    loader=PackageLoader("ukemi", "prompts"),
    autoescape=False,  # noqa: S701 (prompts for a model, not HTML)
    undefined=StrictUndefined,
    keep_trailing_newline=False,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render(prompt_id: str, *, context: str, nonce: str, **variables: Any) -> RenderedPrompt:  # noqa: ANN401
    """Render a prompt with the run's wrapped context pack and its nonce.

    Raises:
        KeyError: Unknown prompt id.
        jinja2.UndefinedError: A variable the template needs is missing.
    """
    spec = PROMPTS[prompt_id]
    template = _ENV.get_template(f"{spec.name}/v{spec.version}.md.j2")
    context_vars = template.new_context({"nonce": nonce, **variables})
    system = "".join(template.blocks["system"](context_vars)).strip()
    context_vars = template.new_context({"nonce": nonce, **variables})
    user = "".join(template.blocks["user"](context_vars)).strip()
    return RenderedPrompt(
        id=spec.id, version=spec.version, system=system, user=user, context=context
    )
