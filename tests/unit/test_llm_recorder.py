"""The recorder behind ``ukemi try --keep-ai-io`` (Q-28)."""

from __future__ import annotations

import json
import stat

import pytest
from pydantic import BaseModel, ConfigDict

from tests.fakes import ScriptedLlm
from ukemi.adapters.llm_recorder import RecordingLlm
from ukemi.domain.errors import ProviderError
from ukemi.ports.llm import RenderedPrompt


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str


def _prompt(prompt_id: str, context: str = "") -> RenderedPrompt:
    return RenderedPrompt(prompt_id, 2, f"system of {prompt_id}", f"user of {prompt_id}", context)


def _call(llm: RecordingLlm, prompt: RenderedPrompt) -> Answer:
    return llm.complete(prompt, Answer, temperature=0.2, max_output_tokens=900).output


def test_each_call_leaves_its_prompt_and_its_answer_in_call_order(tmp_path):
    inner = ScriptedLlm([{"content": "def test_a():\n    assert 1\n"}, {"content": "second"}])
    llm = RecordingLlm(inner, tmp_path / "ai-io")
    first = _call(llm, _prompt("P2", context="module source"))
    _call(llm, _prompt("P3", context="module source"))
    files = sorted(p.name for p in (tmp_path / "ai-io").iterdir())
    context = next(name for name in files if name.startswith("context-"))
    assert files == sorted(
        [
            context,
            "01-P2-v2-prompt.md",
            "01-P2-v2-answer.json",
            "02-P3-v2-prompt.md",
            "02-P3-v2-answer.json",
        ]
    )
    assert (tmp_path / "ai-io" / context).read_text() == "module source"
    prompt = (tmp_path / "ai-io" / "01-P2-v2-prompt.md").read_text()
    assert "temperature 0.2, max_output_tokens 900" in prompt
    assert f"Context: {context}" in prompt
    assert "system of P2" in prompt
    assert "user of P2" in prompt
    answer = json.loads((tmp_path / "ai-io" / "01-P2-v2-answer.json").read_text())
    assert answer == {"content": first.content}
    assert inner.prompts[0].context == "module source"


def test_a_prompt_without_context_says_so(tmp_path):
    llm = RecordingLlm(ScriptedLlm([{"content": "x"}]), tmp_path / "ai-io")
    _call(llm, _prompt("P1"))
    assert "Context: none" in (tmp_path / "ai-io" / "01-P1-v2-prompt.md").read_text()
    assert not list((tmp_path / "ai-io").glob("context-*"))


def test_a_provider_error_is_recorded_then_raised_again(tmp_path):
    error = ProviderError("timeout after 120 s", retryable=True)
    llm = RecordingLlm(ScriptedLlm([error]), tmp_path / "ai-io")
    with pytest.raises(ProviderError) as caught:
        _call(llm, _prompt("P4"))
    assert caught.value is error
    assert (tmp_path / "ai-io" / "01-P4-v2-error.txt").read_text() == "timeout after 120 s\n"
    assert not (tmp_path / "ai-io" / "01-P4-v2-answer.json").exists()


def test_only_the_owner_can_read_what_is_kept(tmp_path):
    llm = RecordingLlm(ScriptedLlm([{"content": "x"}]), tmp_path / "ai-io")
    _call(llm, _prompt("P2", context="code"))
    assert stat.S_IMODE((tmp_path / "ai-io").stat().st_mode) == 0o700
    for path in (tmp_path / "ai-io").iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600, path.name
