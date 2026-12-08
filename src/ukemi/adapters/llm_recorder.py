"""Keeps the AI inputs and outputs of a local ``ukemi try`` run on disk (Q-28).

Logs never carry prompts or completions (spec 13.2). An operator trying Ukemi on their own
repository still needs to see why a candidate was rejected, so ``ukemi try --keep-ai-io`` wraps
the AI adapter with this recorder. It writes files, never log records, and the CLI refuses it
when ``CI=true``.
"""

from __future__ import annotations

import hashlib
import os
from typing import TYPE_CHECKING

from ukemi.domain.errors import ProviderError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import BaseModel

    from ukemi.ports.llm import Completion, Llm, RenderedPrompt

_DIR_MODE = 0o700
_FILE_MODE = 0o600
_HASH_CHARS = 12


class RecordingLlm:
    """Writes every prompt and answer that passes through another ``Llm`` to a directory.

    Each call gets a number, in call order: ``01-P1-v1-prompt.md`` holds the system and user
    parts, then ``01-P1-v1-answer.json`` the validated answer, or ``01-P1-v1-error.txt`` the
    provider error. The context pack is shared by many calls, so it is written once, as
    ``context-<sha256 prefix>.md``, and each prompt file names it. The directory is readable
    by its owner only, because it holds repository code and hidden tests.
    """

    def __init__(self, inner: Llm, directory: Path) -> None:
        """Record the calls made to ``inner`` in ``directory``, created if missing.

        Args:
            inner: The adapter that actually calls the provider.
            directory: Where the files go; the caller empties it first.
        """
        self._inner = inner
        self._directory = directory
        self._calls = 0
        self._contexts: set[str] = set()
        directory.mkdir(mode=_DIR_MODE, parents=True, exist_ok=True)
        directory.chmod(_DIR_MODE)

    def complete[T: BaseModel](
        self,
        prompt: RenderedPrompt,
        output_model: type[T],
        *,
        temperature: float,
        max_output_tokens: int,
    ) -> Completion[T]:
        """Record the prompt, call the inner adapter, then record its answer or its error.

        Raises:
            ProviderError: Raised again, unchanged, once its message is recorded.
        """
        self._calls += 1
        stem = f"{self._calls:02d}-{prompt.id}-v{prompt.version}"
        context = self._record_context(prompt.context)
        header = (
            f"# {prompt.id} v{prompt.version}, temperature {temperature}, "
            f"max_output_tokens {max_output_tokens}\n\nContext: {context}\n"
        )
        body = f"{header}\n## System\n\n{prompt.system}\n\n## User\n\n{prompt.user}\n"
        self._write(f"{stem}-prompt.md", body)
        try:
            completion = self._inner.complete(
                prompt,
                output_model,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        except ProviderError as err:
            self._write(f"{stem}-error.txt", f"{err}\n")
            raise
        self._write(f"{stem}-answer.json", completion.output.model_dump_json(indent=2) + "\n")
        return completion

    def _record_context(self, context: str) -> str:
        """Write the context pack once and return the name the prompt file gives it."""
        if not context:
            return "none"
        digest = hashlib.sha256(context.encode("utf-8")).hexdigest()[:_HASH_CHARS]
        name = f"context-{digest}.md"
        if digest not in self._contexts:
            self._write(name, context)
            self._contexts.add(digest)
        return name

    def _write(self, name: str, text: str) -> None:
        """Write a file that only its owner can read, whatever the umask."""
        path = self._directory / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _FILE_MODE)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        path.chmod(_FILE_MODE)
