"""Test doubles for the ports (spec 5.4): no network, fully scripted."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel

from ukemi.domain.costs import TokenUsage
from ukemi.domain.errors import ProviderError
from ukemi.ports.llm import Completion, RenderedPrompt
from ukemi.ports.scanner import SecretFinding


@dataclass
class ScriptedLlm:
    """Answers each call with the next scripted output (a dict, a JSON string or an error)."""

    answers: list[dict | str | ProviderError]
    cost_eur: float = 0.01
    model: str = "scripted-model"
    prompts: list[RenderedPrompt] = field(default_factory=list)
    temperatures: list[float] = field(default_factory=list)

    def complete(self, prompt, output_model, *, temperature, max_output_tokens):
        self.prompts.append(prompt)
        self.temperatures.append(temperature)
        answer = self.answers.pop(0)
        if isinstance(answer, ProviderError):
            raise answer
        if isinstance(answer, str):
            output = output_model.model_validate_json(answer)
        else:
            output = output_model.model_validate(answer)
        assert isinstance(output, BaseModel)
        return Completion(output, TokenUsage(100, 50), self.cost_eur, self.model, 0.1)


@dataclass
class ScriptedScanner:
    """Reports the given findings for every scan; none by default."""

    findings: tuple[SecretFinding, ...] = ()
    scanned: list[str] = field(default_factory=list)

    def scan_tree(self, root):
        self.scanned.append(str(root))
        return self.findings

    def scan_text(self, text):
        self.scanned.append("<text>")
        return self.findings
