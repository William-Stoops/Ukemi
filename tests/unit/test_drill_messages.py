"""The messages the organiser copies to a participant."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from ukemi.application.drill import HandIn
from ukemi.application.drill_answer import Answer, Survey
from ukemi.application.drill_messages import invitation, verdict
from ukemi.contracts.records import ResultRecord
from ukemi.domain.models import VerdictOutcome

OPENED = datetime(2026, 12, 12, 14, 2, tzinfo=UTC)
SURVEY = Survey(minutes=40, clarity=4, again=True, assistant=False, comment="")


def answer(minutes=39, **changes):
    fields = {
        "exercise_id": "2026-W51-a1b2",
        "login": "alice",
        "patch": "diff",
        "opened_at": OPENED,
        "submitted_at": OPENED + timedelta(minutes=minutes, seconds=12),
    }
    return Answer(**(fields | changes))


def record(outcome=VerdictOutcome.PASSED, attempt=1, passed=4, reason=None):
    return ResultRecord.model_validate_json(
        json.dumps(
            {
                "exercise_id": "2026-W51-a1b2",
                "module": "src/pkg/mod.py",
                "type": "change_request",
                "difficulty": "medium",
                "participant": "hmac:" + "a" * 16,
                "attempt": attempt,
                "head_sha": "0" * 40,
                "outcome": outcome,
                "reason": reason,
                "hidden_passed": passed,
                "hidden_total": 4,
                "regressions": 0,
                "duration_min": 39,
                "judged_at": (OPENED + timedelta(hours=1)).isoformat(),
            }
        )
    )


def test_the_invitation_has_no_greeting_and_one_command():
    assert invitation("alice") == (
        "Here is your Ukemi exercise, attached.\n"
        "When you have 45 minutes ahead of you, open a terminal in the file's folder and run:"
        "\n\n    sh exercise-alice.sh\n\n"
        "Everything then happens in the terminal. You need git and Python."
    )


def test_counts_are_written_with_real_plurals():
    two = record(VerdictOutcome.FAILED, passed=2).model_copy(update={"regressions": 2})
    lines = verdict(HandIn(answer(), two, True, 2), 3).splitlines()
    assert lines[0] == "Your attempt 1 of 3: failed. 2 of 4 hidden tests pass, 2 regressions."
    assert lines[2].startswith("You have 2 attempts left:")
    one = record(VerdictOutcome.FAILED, passed=1).model_copy(update={"regressions": 1})
    assert "1 regression." in verdict(HandIn(answer(), one, True, 1), 2)


def test_a_pass_before_the_last_attempt_asks_for_the_survey():
    text = verdict(HandIn(answer(), record(), judged=True, attempts_left=1), 2)
    assert text.splitlines() == [
        "Your attempt 1 of 2: passed. 4 of 4 hidden tests pass, no regression.",
        "Time: 39 min 12 s between your start and your submission, within the 45 minutes.",
        'To finish, run "sh exercise-alice.sh submit" again without changing anything: your '
        "answers to the survey will be sent, with no new verdict.",
    ]


def test_a_failure_with_attempts_left_asks_for_another_try():
    hand_in = HandIn(answer(minutes=47), record(VerdictOutcome.FAILED, passed=1), True, 1)
    lines = verdict(hand_in, 2).splitlines()
    assert lines[0] == "Your attempt 1 of 2: failed. 1 of 4 hidden tests passes, no regression."
    assert lines[1].endswith("beyond the 45 minutes.")
    assert lines[2] == (
        'You have 1 attempt left: fix your code, then run "sh exercise-alice.sh submit" again.'
    )


def test_the_last_attempt_ends_the_exercise():
    last = answer(last=True, survey=SURVEY)
    text = verdict(HandIn(last, record(VerdictOutcome.PARTIAL, 2, 3), True, 0), 2)
    assert text.splitlines()[-1] == "Thank you for your answers: the exercise is over."


def test_the_same_code_again_keeps_its_verdict_and_its_time():
    same = answer(minutes=200, last=True, survey=SURVEY)
    lines = verdict(HandIn(same, record(), judged=False, attempts_left=1), 2).splitlines()
    assert lines[0].startswith("Your attempt 1 of 2: passed.")
    assert not any(line.startswith("Time") for line in lines)  # the verdict had it
    assert lines[-1].startswith("Your answers to the survey are in, and your verdict stays.")


def test_an_abandonment_and_an_answer_not_judged():
    gave_up = answer(patch="", last=True, abandoned=True, survey=SURVEY)
    assert verdict(HandIn(gave_up, None, False, 2), 2) == (
        "You gave up: thank you for your answers, the exercise is over."
    )
    late = record(VerdictOutcome.NOT_JUDGED, 3, 0, "no_attempts_left")
    first = verdict(HandIn(answer(), late, True, 0), 2).splitlines()[0]
    assert first == "Your attempt 3 of 2: not judged. You had already used your 2 attempts."
