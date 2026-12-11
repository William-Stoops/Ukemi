"""``ukemi drill new --difficulty`` with OpenAI: every draw sends the key read once."""

from __future__ import annotations

import os

import httpx
import pytest
from typer.testing import CliRunner

from tests.conftest import FIXTURES, make_repo
from ukemi.cli import EXIT_CONFIG, EXIT_NOTHING, app

pytestmark = [pytest.mark.git, pytest.mark.slow, pytest.mark.usefixtures("require_gitleaks")]
KEY = "sk-test-openai"


@pytest.fixture
def openai(monkeypatch):
    """OpenAI's API as a transport: 401 without the key, else an answer that never validates.

    No draw ever keeps an exercise, so ``drill new`` makes all of them. Returns the
    Authorization header of every request and the number of clients built.
    """
    from ukemi import cli

    seen: list[str | None] = []
    built: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        if request.headers.get("authorization") != f"Bearer {KEY}":
            error = {"message": "You didn't provide an API key.", "type": "invalid_request_error"}
            return httpx.Response(401, json={"error": error})
        message = {"role": "assistant", "content": "{}", "refusal": None}
        return httpx.Response(
            200,
            json={
                "model": "gpt-6-luna",
                "choices": [{"finish_reason": "stop", "message": message}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 10},
            },
        )

    real = cli.OpenAICompatibleLlm

    def client(**kwargs):
        built.append(kwargs["base_url"])
        return real(**kwargs, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(cli, "OpenAICompatibleLlm", client)
    return seen, built


def config_with(tmp_path, ai):
    shop = (FIXTURES / "shop" / ".ukemi.yml").read_text()
    path = tmp_path / "ukemi.yml"
    path.write_text(shop[: shop.index("ai:")] + f"ai: {ai}\n")
    return path


def drill_new(tmp_path, config, *extra):
    repo = make_repo(FIXTURES / "shop", tmp_path / "shop")
    new = ["drill", "new", str(repo), "--out", str(tmp_path / "drill"), "--config", str(config)]
    week = ["--week", "2026-W51", "--unsafe", *extra]
    return CliRunner().invoke(app, [*new, *week])


def test_every_draw_sends_the_openai_key_read_once(tmp_path, monkeypatch, openai):
    seen, built = openai
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.delenv("UKEMI_LLM_API_KEY", raising=False)
    config = config_with(tmp_path, "openai")
    result = drill_new(tmp_path, config, "--difficulty", "medium", "--max-draws", "3")
    assert result.exit_code == EXIT_NOTHING, result.output
    for draw in (1, 2, 3):
        assert f"draw {draw} of 3: nothing published" in result.output
    assert "AI cost of the 3 draws" in result.output
    assert built == ["https://api.openai.com/v1"]  # one client for every draw
    assert len(seen) >= 3
    assert set(seen) == {f"Bearer {KEY}"}  # never a request without the key
    assert "OPENAI_API_KEY" not in os.environ  # read once, then out of reach of the code run


def test_without_a_key_nothing_is_sent(tmp_path, monkeypatch, openai):
    seen, _ = openai
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("UKEMI_LLM_API_KEY", raising=False)
    result = drill_new(tmp_path, config_with(tmp_path, "openai"), "--difficulty", "medium")
    assert result.exit_code == EXIT_CONFIG, result.output
    assert "no API key for ai: openai: set UKEMI_LLM_API_KEY or OPENAI_API_KEY" in result.output
    assert seen == []
    assert "draw 1" not in result.output
