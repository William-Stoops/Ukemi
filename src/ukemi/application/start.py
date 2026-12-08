"""``/start``: create the participant's answer branch and record the start time (spec 8.1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application._text import render
from ukemi.domain.errors import ForgeError

if TYPE_CHECKING:
    from ukemi.contracts.exercise import ExerciseFile
    from ukemi.ports.forge import BranchHead, Forge

LOGIN: Final = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")


def answer_branch(exercise_id: str, login: str) -> str:
    """``answer/<id>/<login>``, refusing logins GitHub would not allow."""
    if not LOGIN.match(login):
        raise ForgeError(f"invalid login {login!r}")
    return f"answer/{exercise_id}/{login}"


def start_subject(exercise_id: str, login: str) -> str:
    """Subject of the empty start commit, the trusted start time."""
    return f"ukemi: start {exercise_id} {login}"


@dataclass(frozen=True, slots=True)
class Start:
    """The answer branch and its start commit."""

    branch: str
    start: BranchHead
    created: bool


class StartAttempt:
    """Use case behind ``/start``; a second ``/start`` is idempotent."""

    def __init__(self, forge: Forge) -> None:
        """Inject the forge."""
        self._forge = forge

    def execute(
        self, exercise: ExerciseFile, login: str, issue_number: int | None, clone_url: str
    ) -> Start:
        """Create the branch and the start commit, or return the existing ones.

        Raises:
            ForgeError: Invalid login, or the exercise branch is missing.
        """
        branch = answer_branch(exercise.id, login)
        subject = start_subject(exercise.id, login)
        existing = self._forge.bot_commit(branch, subject)
        created = existing is None
        if existing is None:
            self._forge.create_branch(branch, exercise.branch)
            existing = self._forge.add_empty_commit(branch, subject)
        if issue_number is not None:
            self._forge.comment(
                issue_number,
                render(
                    "start_comment.md.j2",
                    branch=branch,
                    clone_url=clone_url,
                    base_branch=exercise.branch,
                    target_minutes=exercise.target_minutes,
                    max_attempts=exercise.max_attempts,
                ),
            )
        return Start(branch, existing, created)
