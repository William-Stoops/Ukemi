"""``ukemi judge record``: comment the verdict and append the result (spec 8.4).

This step holds the write permissions; it never touches participant code or secrets. The
verdict it receives was derived from participant-influenced output, so it is validated again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ukemi.application._text import render
from ukemi.contracts.records import ResultRecord
from ukemi.domain.models import VerdictOutcome

if TYPE_CHECKING:
    from ukemi.ports.forge import Forge
    from ukemi.ports.store import ResultStore


class RecordResult:
    """Use case behind the record job."""

    def __init__(self, forge: Forge, store: ResultStore) -> None:
        """Inject the forge and the result store."""
        self._forge = forge
        self._store = store

    def execute(self, verdict_json: str, pull_number: int, max_attempts: int) -> ResultRecord:
        """Validate, comment, append.

        Raises:
            pydantic.ValidationError: The verdict is not a valid result record.
        """
        record = ResultRecord.model_validate_json(verdict_json, strict=True)
        consumed = (
            record.attempt
            if record.outcome is not VerdictOutcome.NOT_JUDGED
            else (record.attempt - 1)
        )
        attempts_left = max(0, max_attempts - consumed)
        self._forge.comment(
            pull_number, render("verdict_comment.md.j2", record=record, attempts_left=attempts_left)
        )
        self._store.append(record.to_line())
        return record
