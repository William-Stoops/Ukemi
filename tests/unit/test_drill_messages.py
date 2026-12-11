"""The messages the organiser copies to a participant (French, for the pilot)."""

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
        "Voici ton exercice Ukemi, en pièce jointe.\n"
        "Quand tu as 45 minutes devant toi, ouvre un terminal dans le dossier du fichier et "
        "lance :\n\n    sh exercice-alice.sh\n\n"
        "Tout se passe ensuite dans le terminal. Il te faut git et Python."
    )


def test_counts_are_written_with_real_plurals():
    two = record(VerdictOutcome.FAILED, passed=2).model_copy(update={"regressions": 2})
    lines = verdict(HandIn(answer(), two, True, 2), 3).splitlines()
    assert lines[0] == "Ton rendu 1 sur 3 : échoué. 2 tests cachés sur 4 passent, 2 régressions."
    assert lines[2].startswith("Il te reste 2 tentatives :")
    one = record(VerdictOutcome.FAILED, passed=1).model_copy(update={"regressions": 1})
    assert "1 régression." in verdict(HandIn(answer(), one, True, 1), 2)


def test_a_pass_before_the_last_attempt_asks_for_the_survey():
    text = verdict(HandIn(answer(), record(), judged=True, attempts_left=1), 2)
    assert text.splitlines() == [
        "Ton rendu 1 sur 2 : réussi. 4 tests cachés sur 4 passent, aucune régression.",
        "Durée : 39 min 12 s entre ton début et ton rendu, dans les 45 minutes.",
        "Pour terminer, relance « sh exercice-alice.sh rendre » sans rien changer : tes réponses "
        "au questionnaire partiront, sans nouveau jugement.",
    ]


def test_a_failure_with_attempts_left_asks_for_another_try():
    hand_in = HandIn(answer(minutes=47), record(VerdictOutcome.FAILED, passed=1), True, 1)
    lines = verdict(hand_in, 2).splitlines()
    assert lines[0] == "Ton rendu 1 sur 2 : échoué. 1 test caché sur 4 passe, aucune régression."
    assert lines[1].endswith("au-delà des 45 minutes.")
    assert lines[2] == (
        "Il te reste 1 tentative : corrige, puis relance « sh exercice-alice.sh rendre »."
    )


def test_the_last_attempt_ends_the_exercise():
    last = answer(last=True, survey=SURVEY)
    text = verdict(HandIn(last, record(VerdictOutcome.PARTIAL, 2, 3), True, 0), 2)
    assert text.splitlines()[-1] == "Merci pour tes réponses : l'exercice est terminé."


def test_the_same_code_again_keeps_its_verdict_and_its_time():
    same = answer(minutes=200, last=True, survey=SURVEY)
    lines = verdict(HandIn(same, record(), judged=False, attempts_left=1), 2).splitlines()
    assert lines[0].startswith("Ton rendu 1 sur 2 : réussi.")
    assert not any(line.startswith("Durée") for line in lines)  # the verdict had it
    assert lines[-1].startswith("Tes réponses au questionnaire sont bien reçues")


def test_an_abandonment_and_an_answer_not_judged():
    gave_up = answer(patch="", last=True, abandoned=True, survey=SURVEY)
    assert verdict(HandIn(gave_up, None, False, 2), 2) == (
        "Abandon bien reçu, merci pour tes réponses : l'exercice est terminé."
    )
    late = record(VerdictOutcome.NOT_JUDGED, 3, 0, "no_attempts_left")
    first = verdict(HandIn(answer(), late, True, 0), 2).splitlines()[0]
    assert first == "Ton rendu 3 sur 2 : non jugé. Tu avais déjà utilisé tes 2 tentatives."
