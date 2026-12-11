"""What the organiser of a drill copies to a participant.

Two messages: the invitation sent with ``exercise-<login>.sh``, and the verdict of each answer
judged. The verdict's last line says what comes next, so that the exercise ends the way the
pre-registration defines it: when the survey comes back.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from ukemi.application.drill_answer import exercise_name
from ukemi.application.publish import DRILL_SLOT_MINUTES
from ukemi.domain.models import VerdictOutcome

if TYPE_CHECKING:
    from ukemi.application.drill import HandIn

_OUTCOMES: Final = {
    VerdictOutcome.PASSED: "passed",
    VerdictOutcome.PARTIAL: "partial",
    VerdictOutcome.FAILED: "failed",
    VerdictOutcome.NOT_JUDGED: "not judged",
}


def invitation(login: str) -> str:
    """The message sent with the participant's file; the organiser adds the greeting."""
    return (
        "Here is your Ukemi exercise, attached.\n"
        f"When you have {DRILL_SLOT_MINUTES} minutes ahead of you, open a terminal in the "
        "file's folder and run:\n"
        "\n"
        f"    sh {exercise_name(login)}\n"
        "\n"
        "Everything then happens in the terminal. You need git and Python."
    )


def verdict(hand_in: HandIn, max_attempts: int) -> str:
    """The message for one answer handled: verdict, hidden tests, duration, what comes next."""
    answer, record = hand_in.answer, hand_in.record
    run = f"sh {exercise_name(answer.login)} submit"
    lines: list[str] = []
    if answer.abandoned:
        lines.append("You gave up: thank you for your answers, the exercise is over.")
        return "\n".join(lines)
    if record is not None:
        outcome = _OUTCOMES[record.outcome]
        verb = "passes" if record.hidden_passed == 1 else "pass"
        tests = f"{record.hidden_passed} of {record.hidden_total} hidden tests {verb}"
        regressions = (
            "no regression" if record.regressions == 0 else _count(record.regressions, "regression")
        )
        head = f"Your attempt {record.attempt} of {max_attempts}: {outcome}."
        if record.outcome is VerdictOutcome.NOT_JUDGED:
            lines.append(f"{head} {_not_judged(record.reason, max_attempts)}")
        else:
            lines.append(f"{head} {tests}, {regressions}.")
    if hand_in.judged:  # the same code sent again was timed with its first verdict
        spent = answer.submitted_at - answer.opened_at
        minutes, seconds = divmod(int(spent.total_seconds()), 60)
        within = "within" if spent.total_seconds() <= DRILL_SLOT_MINUTES * 60 else "beyond"
        lines.append(
            f"Time: {minutes} min {seconds:02d} s between your start and your submission, "
            f"{within} the {DRILL_SLOT_MINUTES} minutes."
        )
    lines.append(_next(hand_in, run))
    return "\n".join(lines)


def _not_judged(reason: object, max_attempts: int) -> str:
    if str(reason) == "no_attempts_left":
        return f"You had already used your {max_attempts} attempts."
    if str(reason) == "forbidden_file":
        return "It changes a protected file (tests or configuration)."
    return f"Reason: {reason}."


def _next(hand_in: HandIn, run: str) -> str:
    answer, record = hand_in.answer, hand_in.record
    if answer.last and not hand_in.judged:
        return "Your answers to the survey are in, and your verdict stays. The exercise is over."
    if answer.last:
        return "Thank you for your answers: the exercise is over."
    if record is not None and record.outcome is VerdictOutcome.PASSED:
        return (
            f'To finish, run "{run}" again without changing anything: your answers to the '
            "survey will be sent, with no new verdict."
        )
    if hand_in.attempts_left > 0:
        left = _count(hand_in.attempts_left, "attempt")
        return f'You have {left} left: fix your code, then run "{run}" again.'
    return (
        f'You have used all your attempts. To finish, run "{run}" again: your answers to the '
        "survey will be sent, with no new verdict."
    )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
