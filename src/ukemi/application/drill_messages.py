"""What the organiser of a drill copies to a participant, in French for the pilot.

Two messages: the invitation sent with ``exercice-<login>.sh``, and the verdict of each answer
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
    VerdictOutcome.PASSED: "réussi",
    VerdictOutcome.PARTIAL: "partiel",
    VerdictOutcome.FAILED: "échoué",
    VerdictOutcome.NOT_JUDGED: "non jugé",
}


def invitation(login: str) -> str:
    """The message sent with the participant's file; the organiser adds the greeting."""
    return (
        "Voici ton exercice Ukemi, en pièce jointe.\n"
        f"Quand tu as {DRILL_SLOT_MINUTES} minutes devant toi, ouvre un terminal dans le "
        "dossier du fichier et lance :\n"
        "\n"
        f"    sh {exercise_name(login)}\n"
        "\n"
        "Tout se passe ensuite dans le terminal. Il te faut git et Python."
    )


def verdict(hand_in: HandIn, max_attempts: int) -> str:
    """The message for one answer handled: verdict, hidden tests, duration, what comes next."""
    answer, record = hand_in.answer, hand_in.record
    run = f"sh {exercise_name(answer.login)} rendre"
    lines: list[str] = []
    if answer.abandoned:
        lines.append("Abandon bien reçu, merci pour tes réponses : l'exercice est terminé.")
        return "\n".join(lines)
    if record is not None:
        outcome = _OUTCOMES[record.outcome]
        tests = (
            f"{record.hidden_passed} test caché sur {record.hidden_total} passe"
            if record.hidden_passed <= 1
            else f"{record.hidden_passed} tests cachés sur {record.hidden_total} passent"
        )
        regressions = (
            "aucune régression"
            if record.regressions == 0
            else _count(record.regressions, "régression")
        )
        head = f"Ton rendu {record.attempt} sur {max_attempts} : {outcome}."
        if record.outcome is VerdictOutcome.NOT_JUDGED:
            lines.append(f"{head} {_not_judged(record.reason, max_attempts)}")
        else:
            lines.append(f"{head} {tests}, {regressions}.")
    if hand_in.judged:  # the same code sent again was timed with its first verdict
        spent = answer.submitted_at - answer.opened_at
        minutes, seconds = divmod(int(spent.total_seconds()), 60)
        within = "dans les" if spent.total_seconds() <= DRILL_SLOT_MINUTES * 60 else "au-delà des"
        lines.append(
            f"Durée : {minutes} min {seconds:02d} s entre ton début et ton rendu, "
            f"{within} {DRILL_SLOT_MINUTES} minutes."
        )
    lines.append(_next(hand_in, run))
    return "\n".join(lines)


def _not_judged(reason: object, max_attempts: int) -> str:
    if str(reason) == "no_attempts_left":
        return f"Tu avais déjà utilisé tes {max_attempts} tentatives."
    if str(reason) == "forbidden_file":
        return "Il modifie un fichier protégé (tests ou configuration)."
    return f"Raison : {reason}."


def _next(hand_in: HandIn, run: str) -> str:
    answer, record = hand_in.answer, hand_in.record
    if answer.last and not hand_in.judged:
        return (
            "Tes réponses au questionnaire sont bien reçues, ton verdict ne change pas. "
            "L'exercice est terminé."
        )
    if answer.last:
        return "Merci pour tes réponses : l'exercice est terminé."
    if record is not None and record.outcome is VerdictOutcome.PASSED:
        return (
            f"Pour terminer, relance « {run} » sans rien changer : tes réponses au "
            "questionnaire partiront, sans nouveau jugement."
        )
    if hand_in.attempts_left > 0:
        left = _count(hand_in.attempts_left, "tentative")
        return f"Il te reste {left} : corrige, puis relance « {run} »."
    return (
        f"Tu as utilisé toutes tes tentatives. Pour terminer, relance « {run} » : tes réponses "
        "au questionnaire partiront, sans nouveau jugement."
    )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
