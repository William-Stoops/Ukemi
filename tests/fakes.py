"""Test doubles for the ports (spec 5.4): no network, fully scripted."""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from ukemi.adapters._llm_common import OutputInvalidError, invalid_after_repair, parse_output
from ukemi.domain.authorship import AuthoredCommit
from ukemi.domain.costs import TokenUsage
from ukemi.domain.errors import UkemiError
from ukemi.ports.llm import Completion, RenderedPrompt
from ukemi.ports.scanner import SecretFinding


@dataclass
class Repaired:
    """A scripted answer that the adapter obtained with its single repair call."""

    answer: dict | str


@dataclass
class ScriptedLlm:
    """Answers each call with the next scripted output (a dict, a JSON string or an error).

    Like a real adapter, an answer that does not validate raises the ``ProviderError`` of a
    failed repair call, and a ``Repaired`` answer reports one repair call.
    """

    answers: list[dict | str | Repaired | UkemiError]
    cost_eur: float = 0.01
    model: str = "scripted-model"
    prompts: list[RenderedPrompt] = field(default_factory=list)
    temperatures: list[float] = field(default_factory=list)
    max_output_tokens: list[int] = field(default_factory=list)

    def complete(self, prompt, output_model, *, temperature, max_output_tokens):
        self.prompts.append(prompt)
        self.temperatures.append(temperature)
        self.max_output_tokens.append(max_output_tokens)
        answer = self.answers.pop(0)
        if isinstance(answer, UkemiError):
            raise answer
        repairs = 0
        if isinstance(answer, Repaired):
            answer, repairs = answer.answer, 1
        text = answer if isinstance(answer, str) else json.dumps(answer)
        try:
            output = parse_output(text, output_model)
        except OutputInvalidError as err:
            raise invalid_after_repair(err.summary, cost_eur=2 * self.cost_eur) from err
        assert isinstance(output, BaseModel)
        return Completion(
            output, TokenUsage(100, 50), self.cost_eur, self.model, 0.1, repair_calls=repairs
        )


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


class ServedModels:
    """A self-hosted server's ``/v1/models``, scripted (the ``ModelDirectory`` port)."""

    def __init__(self, *models, error=None):
        from ukemi.ports.llm import ServedModel

        self._models = tuple(
            model if isinstance(model, ServedModel) else ServedModel(model, None)
            for model in models
        )
        self._error = error

    def models(self):
        if self._error is not None:
            raise self._error
        return self._models


@dataclass
class FakeHistory:
    """``History`` over given commits (oldest first) and given trees, keyed by ref or sha."""

    commits_given: tuple[AuthoredCommit, ...] = ()
    trees: dict[str, dict[str, str]] = field(default_factory=dict)
    calls: list[tuple[Path, str]] = field(default_factory=list)

    def commits(self, repo: Path, ref: str = "HEAD") -> tuple[AuthoredCommit, ...]:
        self.calls.append((repo, ref))
        return self.commits_given

    def files(self, repo: Path, ref: str = "HEAD") -> tuple[str, ...]:
        return tuple(sorted(self.trees.get(ref, {})))

    def texts(self, repo: Path, ref: str, paths: Collection[str]) -> dict[str, str]:
        tree = self.trees.get(ref, {})
        return {path: tree[path] for path in paths if path in tree}
